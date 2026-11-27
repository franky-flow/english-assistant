"""History: every Write/Lookup/Ask/Translate answer, stored so it can be reopened without calling the model."""

import re
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, literal_column, or_, select

from app.auth.deps import DB, CurrentUser
from app.db import UTCDateTime
from app.models import Card, Entry, EntryKind, Mistake
from app.write.diff import word_diff
from app.write.false_friends import find_false_friends
from app.write.routes import false_friend_notes

router = APIRouter()

_MD = re.compile(r"[*_`#>|]+")


class EntrySummary(BaseModel):
    id: int
    kind: EntryKind
    input: str
    summary: str
    created_at: UTCDateTime


class EntriesPage(BaseModel):
    items: list[EntrySummary]
    next_cursor: int | None


class EntryDetail(BaseModel):
    id: int
    kind: EntryKind
    input: str
    output: dict[str, Any]
    profile: str
    model: str
    cached: bool
    created_at: UTCDateTime
    extra: dict[str, Any]


def summarize(kind: str, out: dict[str, Any]) -> str:
    try:
        if kind == EntryKind.write:
            n = len(out["errors"])
            return f"{n} mistake{'s' if n != 1 else ''} · {out['corrected']}"[:160]
        if kind == EntryKind.lookup:
            return f"{out['headword']}: {', '.join(out['translations'])}"[:160]
        if kind == EntryKind.ask:
            return " ".join(_MD.sub("", out["answer_md"]).split())[:160]
        if kind == EntryKind.translate:
            return " ".join(out["translation"].split())[:160]
    except (KeyError, TypeError):
        pass
    return ""


@router.get("/entries", response_model=EntriesPage)
async def list_entries(
    db: DB,
    user: CurrentUser,
    kind: EntryKind | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: int | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> EntriesPage:
    query = select(Entry).where(Entry.user_id == user.id)
    if kind:
        query = query.where(Entry.kind == kind)
    if cursor:
        query = query.where(Entry.id < cursor)
    if q and q.strip():
        q = q.strip()
        like = Entry.input.ilike("%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%", "\\")
        if db.get_bind().dialect.name == "postgresql":
            # Same expression as the GIN index ix_entries_input_fts. LIKE also catches partial words.
            simple = literal_column("'simple'::regconfig")
            fts = func.to_tsvector(simple, Entry.input).op("@@")(func.websearch_to_tsquery(simple, q))
            query = query.where(or_(fts, like))
        else:
            query = query.where(like)
    rows = (await db.scalars(query.order_by(Entry.id.desc()).limit(limit + 1))).all()
    page = rows[:limit]
    return EntriesPage(
        items=[
            EntrySummary(
                id=e.id, kind=e.kind, input=e.input, summary=summarize(e.kind, e.output), created_at=e.created_at
            )
            for e in page
        ],
        next_cursor=page[-1].id if len(rows) > limit else None,
    )


async def _own_entry(db, user, entry_id: int) -> Entry:
    entry = await db.get(Entry, entry_id)
    if entry is None or entry.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entry not found")
    return entry


@router.get("/entries/{entry_id}", response_model=EntryDetail)
async def get_entry(entry_id: int, db: DB, user: CurrentUser) -> EntryDetail:
    e = await _own_entry(db, user, entry_id)
    extra: dict[str, Any] = {}
    if e.kind == EntryKind.write:
        rows = (
            await db.execute(
                select(Mistake.id, Card.id)
                .outerjoin(Card, Card.source_mistake_id == Mistake.id)
                .where(Mistake.entry_id == e.id, Mistake.user_id == user.id)
                .order_by(Mistake.id)
            )
        ).all()
        extra = {
            "diff": word_diff(e.input, e.output["corrected"]),
            "false_friends": false_friend_notes(find_false_friends(e.input)),
            "mistakes": [{"id": m, "card_id": c} for m, c in rows],
        }
    return EntryDetail(
        id=e.id,
        kind=e.kind,
        input=e.input,
        output=e.output,
        profile=e.profile,
        model=e.model,
        cached=e.cached,
        created_at=e.created_at,
        extra=extra,
    )


@router.delete("/entries/{entry_id}", status_code=204)
async def delete_entry(entry_id: int, db: DB, user: CurrentUser) -> None:
    """Deletes the entry and its mistakes; cards made from it are kept."""
    await db.delete(await _own_entry(db, user, entry_id))
    await db.commit()
