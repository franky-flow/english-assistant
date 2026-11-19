"""Admin: user accounts and model usage (DESIGN.md §6). Every route requires an admin."""

from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import DB, AdminUser
from app.auth.security import hash_password
from app.db import UTCDateTime, utcnow
from app.models import CEFR, Card, Entry, ExplainLang, LLMCall, ReviewLog, User, UserSession

router = APIRouter(prefix="/admin")

MIN_PASSWORD = 10


class AdminUserOut(BaseModel):
    id: int
    username: str
    display_name: str
    is_admin: bool
    is_active: bool
    cefr_level: CEFR
    explain_lang: ExplainLang
    cloud_allowed: bool
    cloud_daily_limit: int
    created_at: UTCDateTime
    last_seen: UTCDateTime | None
    entries: int
    cards: int
    reviews_7d: int


class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    display_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=MIN_PASSWORD, max_length=256)
    is_admin: bool = False
    cefr_level: CEFR = CEFR.B1
    explain_lang: ExplainLang = ExplainLang.es
    cloud_allowed: bool = False
    cloud_daily_limit: int = Field(default=20, ge=0, le=1000)

    @field_validator("username")
    @classmethod
    def lower(cls, v: str) -> str:
        return v.lower()


class UserPatch(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    is_admin: bool | None = None
    is_active: bool | None = None
    cefr_level: CEFR | None = None
    explain_lang: ExplainLang | None = None
    cloud_allowed: bool | None = None
    cloud_daily_limit: int | None = Field(default=None, ge=0, le=1000)


class PasswordReset(BaseModel):
    password: str = Field(min_length=MIN_PASSWORD, max_length=256)


async def _counts(db: AsyncSession, model, col, since: datetime | None = None) -> dict[int, int]:
    q = select(model.user_id, func.count(model.id)).group_by(model.user_id)
    if since is not None:
        q = q.where(col >= since)
    return dict((await db.execute(q)).all())


async def _out(db: AsyncSession, users: list[User]) -> list[AdminUserOut]:
    entries = await _counts(db, Entry, Entry.created_at)
    cards = await _counts(db, Card, Card.created_at)
    reviews = await _counts(db, ReviewLog, ReviewLog.reviewed_at, utcnow() - timedelta(days=7))
    seen = dict(
        (
            await db.execute(
                select(UserSession.user_id, func.max(UserSession.last_seen_at)).group_by(UserSession.user_id)
            )
        ).all()
    )
    return [
        AdminUserOut(
            id=u.id,
            username=u.username,
            display_name=u.display_name,
            is_admin=u.is_admin,
            is_active=u.is_active,
            cefr_level=CEFR(u.cefr_level),
            explain_lang=ExplainLang(u.explain_lang),
            cloud_allowed=u.cloud_allowed,
            cloud_daily_limit=u.cloud_daily_limit,
            created_at=u.created_at,
            last_seen=seen.get(u.id),
            entries=entries.get(u.id, 0),
            cards=cards.get(u.id, 0),
            reviews_7d=reviews.get(u.id, 0),
        )
        for u in users
    ]


async def _user(db: AsyncSession, user_id: int) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return user


@router.get("/users", response_model=list[AdminUserOut])
async def list_users(db: DB, admin: AdminUser) -> list[AdminUserOut]:
    return await _out(db, list((await db.scalars(select(User).order_by(User.id))).all()))


@router.post("/users", response_model=AdminUserOut, status_code=201)
async def create_user(body: UserCreate, db: DB, admin: AdminUser) -> AdminUserOut:
    if await db.scalar(select(User.id).where(User.username == body.username)):
        raise HTTPException(status.HTTP_409_CONFLICT, "That username is taken")
    user = User(**body.model_dump(exclude={"password"}), password_hash=hash_password(body.password))
    db.add(user)
    await db.commit()
    return (await _out(db, [user]))[0]


@router.patch("/users/{user_id}", response_model=AdminUserOut)
async def update_user(user_id: int, body: UserPatch, db: DB, admin: AdminUser) -> AdminUserOut:
    user = await _user(db, user_id)
    changes = body.model_dump(exclude_none=True)
    if user.id == admin.id and (changes.get("is_admin") is False or changes.get("is_active") is False):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You can't remove your own admin rights or disable yourself")
    for k, v in changes.items():
        setattr(user, k, v)
    if changes.get("is_active") is False:  # log them out everywhere
        await db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    await db.commit()
    return (await _out(db, [user]))[0]


@router.post("/users/{user_id}/password", status_code=204)
async def reset_password(user_id: int, body: PasswordReset, db: DB, admin: AdminUser) -> Response:
    """Sets a new password and ends the user's sessions (they log in again with it)."""
    user = await _user(db, user_id)
    user.password_hash = hash_password(body.password)
    if user.id != admin.id:
        await db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    await db.commit()
    return Response(status_code=204)


# --- usage ---------------------------------------------------------------------------------------


class UsageRow(BaseModel):
    key: str  # day, user, task or profile depending on the table
    calls: int  # model calls, cache hits excluded
    cache_hits: int
    failed: int
    tokens_out: int
    avg_latency_s: float | None
    cost_usd: float


class CallError(BaseModel):
    created_at: UTCDateTime
    task: str
    profile: str
    username: str | None
    error: str | None


class UsageOut(BaseModel):
    days: int
    totals: UsageRow
    by_day: list[UsageRow]
    by_user: list[UsageRow]
    by_task: list[UsageRow]
    by_profile: list[UsageRow]
    recent_errors: list[CallError]


def _agg(key, since: datetime, *where):
    is_call = LLMCall.cache_hit.is_(False)
    return (
        select(
            key,
            func.count(LLMCall.id).filter(is_call),
            func.count(LLMCall.id).filter(LLMCall.cache_hit.is_(True)),
            func.count(LLMCall.id).filter(LLMCall.ok.is_(False)),
            func.coalesce(func.sum(LLMCall.tokens_out), 0),
            func.avg(LLMCall.latency_ms).filter(is_call, LLMCall.ok.is_(True)),
            func.coalesce(func.sum(LLMCall.cost_usd), 0.0),
        )
        .where(LLMCall.created_at >= since, *where)
        .group_by(key)
    )


def _rows(result, label=str) -> list[UsageRow]:
    return [
        UsageRow(
            key=label(k),
            calls=c,
            cache_hits=h,
            failed=f,
            tokens_out=t,
            avg_latency_s=round(lat / 1000, 1) if lat is not None else None,
            cost_usd=round(cost or 0, 4),
        )
        for k, c, h, f, t, lat, cost in result
    ]


@router.get("/usage", response_model=UsageOut)
async def usage(db: DB, admin: AdminUser, days: Annotated[int, Query(ge=1, le=365)] = 30) -> UsageOut:
    since = utcnow() - timedelta(days=days)
    names = dict((await db.execute(select(User.id, User.username))).all())
    by_user = _rows(
        (await db.execute(_agg(LLMCall.user_id, since))).all(),
        lambda uid: names.get(uid, "(system)") if uid is not None else "(system)",
    )
    # Days are bucketed in Python: date functions differ between Postgres and SQLite.
    per_day: dict[date, list] = {}
    for created, cache_hit, ok, tokens, latency, cost in (
        await db.execute(
            select(
                LLMCall.created_at,
                LLMCall.cache_hit,
                LLMCall.ok,
                LLMCall.tokens_out,
                LLMCall.latency_ms,
                LLMCall.cost_usd,
            ).where(LLMCall.created_at >= since)
        )
    ).all():
        d = created.date()
        row = per_day.setdefault(d, [0, 0, 0, 0, [], 0.0])
        if cache_hit:
            row[1] += 1
        else:
            row[0] += 1
            if ok and latency is not None:
                row[4].append(latency)
        if not ok:
            row[2] += 1
        row[3] += tokens or 0
        row[5] += cost or 0
    by_day = [
        UsageRow(
            key=d.isoformat(),
            calls=r[0],
            cache_hits=r[1],
            failed=r[2],
            tokens_out=r[3],
            avg_latency_s=round(sum(r[4]) / len(r[4]) / 1000, 1) if r[4] else None,
            cost_usd=round(r[5], 4),
        )
        for d, r in sorted(per_day.items(), reverse=True)
    ]
    errors = (
        await db.execute(
            select(LLMCall.created_at, LLMCall.task, LLMCall.profile, LLMCall.user_id, LLMCall.error)
            .where(LLMCall.ok.is_(False), LLMCall.created_at >= since)
            .order_by(LLMCall.id.desc())
            .limit(10)
        )
    ).all()
    by_profile = _rows((await db.execute(_agg(LLMCall.profile, since))).all())
    calls = sum(r.calls for r in by_profile)
    totals = UsageRow(
        key="all",
        calls=calls,
        cache_hits=sum(r.cache_hits for r in by_profile),
        failed=sum(r.failed for r in by_profile),
        tokens_out=sum(r.tokens_out for r in by_profile),
        avg_latency_s=round(sum((r.avg_latency_s or 0) * r.calls for r in by_profile) / calls, 1) if calls else None,
        cost_usd=round(sum(r.cost_usd for r in by_profile), 4),
    )
    return UsageOut(
        days=days,
        totals=totals,
        by_day=by_day,
        by_user=sorted(by_user, key=lambda r: -r.calls),
        by_task=sorted(_rows((await db.execute(_agg(LLMCall.task, since))).all()), key=lambda r: -r.calls),
        by_profile=by_profile,
        recent_errors=[
            CallError(created_at=c, task=t, profile=p, username=names.get(u) if u else None, error=e)
            for c, t, p, u, e in errors
        ],
    )
