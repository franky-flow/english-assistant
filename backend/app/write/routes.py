from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import DB, CurrentUser
from app.cards.routes import cloze_from_mistake
from app.db import as_utc
from app.entries import stream_task
from app.languagetool import LTMatch
from app.models import Card, Entry, EntryKind, Mistake, Mode, User
from app.sse import sse
from app.write.diff import word_diff
from app.write.false_friends import FalseFriend, find_false_friends
from app.write.langcheck import language_check as _language_check
from app.write.prompt import build_messages, prompt_version
from app.write.schema import ErrorCategory, WriteOut

router = APIRouter()

MAX_TEXT = 2000


class WriteIn(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_TEXT)
    mode: Mode | None = None

    @field_validator("text")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("text is empty")
        return v


class CheckIn(BaseModel):
    text: str = Field(max_length=MAX_TEXT)


class CheckOut(BaseModel):
    available: bool
    matches: list[LTMatch]


def language_check(expected: str):
    return _language_check(expected, lambda d: [e["explanation"] for e in d["errors"]] + [d["overall_feedback"]])


def clean_result(data: dict[str, Any]) -> dict[str, Any]:
    """Drop no-op 'errors' (original == correction), which small models sometimes emit."""
    errors = [e for e in data["errors"] if e["original"].strip() != e["correction"].strip()]
    return {**data, "errors": errors}


def false_friend_notes(false_friends: list[FalseFriend]) -> list[dict[str, str]]:
    # Shown as fixed notes: the local model misses most false friends even with hints.
    return [{k: v for k, v in asdict(ff).items() if k != "forms"} for ff in false_friends]


def write_on_save(user: User):
    async def on_save(s: AsyncSession, entry: Entry) -> dict[str, Any]:
        out = []
        for e in entry.output["errors"]:
            m = Mistake(
                user_id=user.id,
                entry_id=entry.id,
                category=e["category"],
                original=e["original"],
                correction=e["correction"],
                explanation=e["explanation"],
            )
            s.add(m)
            await s.flush()
            card = await cloze_from_mistake(s, user.id, m, entry.output["corrected"]) if user.auto_cloze else None
            out.append({"id": m.id, "card_id": card.id if card else None})
        return {"mistakes": out}  # aligned with result.errors

    return on_save


@router.post("/write", response_class=EventSourceResponse)
async def write(body: WriteIn, request: Request, user: CurrentUser):
    """SSE: lt → queued* → delta* → retry? → done | error. See DESIGN.md §5.1."""
    text = body.text
    matches = await request.app.state.lt.check(text)
    yield sse("lt", {"available": matches is not None, "matches": [m.model_dump() for m in matches or []]})

    false_friends = find_false_friends(text)
    async for ev in stream_task(
        request,
        user,
        kind=EntryKind.write,
        text=text,
        prompt_version=prompt_version(),
        messages=build_messages(text, user.cefr_level, user.explain_lang, matches or [], false_friends),
        schema=WriteOut,
        cache_input={"text": text, "level": user.cefr_level, "lang": user.explain_lang},
        mode=body.mode,
        check=language_check(user.explain_lang),
        clean=clean_result,
        on_save=write_on_save(user),
        done_extra=lambda data: {
            "diff": word_diff(text, data["corrected"]),
            "false_friends": false_friend_notes(false_friends),
        },
    ):
        yield ev


@router.post("/write/check", response_model=CheckOut)
async def quick_check(body: CheckIn, request: Request, user: CurrentUser) -> CheckOut:
    """LanguageTool only, for underlining while the user types."""
    if not body.text.strip():
        return CheckOut(available=True, matches=[])
    matches = await request.app.state.lt.check(body.text)
    return CheckOut(available=matches is not None, matches=matches or [])


class MistakeOut(BaseModel):
    id: int
    entry_id: int
    category: ErrorCategory
    original: str
    correction: str
    explanation: str
    created_at: str
    card_id: int | None


class MistakesOut(BaseModel):
    counts: dict[str, int]
    items: list[MistakeOut]


@router.get("/mistakes", response_model=MistakesOut)
async def list_mistakes(
    db: DB,
    user: CurrentUser,
    category: ErrorCategory | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> MistakesOut:
    counts = dict(
        (
            await db.execute(
                select(Mistake.category, func.count(Mistake.id))
                .where(Mistake.user_id == user.id)
                .group_by(Mistake.category)
            )
        ).all()
    )
    q = select(Mistake, Card.id).outerjoin(Card, Card.source_mistake_id == Mistake.id).where(Mistake.user_id == user.id)
    if category:
        q = q.where(Mistake.category == category)
    rows = (await db.execute(q.order_by(Mistake.created_at.desc(), Mistake.id.desc()).limit(limit))).all()
    items = [
        MistakeOut(
            id=m.id,
            entry_id=m.entry_id,
            category=ErrorCategory(m.category),
            original=m.original,
            correction=m.correction,
            explanation=m.explanation,
            created_at=as_utc(m.created_at).isoformat(),
            card_id=card_id,
        )
        for m, card_id in rows
    ]
    return MistakesOut(counts=counts, items=items)
