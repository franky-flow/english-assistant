from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from app.auth.deps import DB, CurrentUser
from app.languagetool import LTMatch
from app.llm.client import Done
from app.models import Entry, EntryKind, Mistake, Mode, User
from app.sse import llm_event_to_sse, sse
from app.write.diff import word_diff
from app.write.false_friends import find_false_friends
from app.write.langcheck import wrong_language
from app.write.prompt import LANG_NAMES, build_messages, prompt_version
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
    def check(data: dict[str, Any]) -> str | None:
        texts = [e["explanation"] for e in data["errors"]] + [data["overall_feedback"]]
        if (got := wrong_language(texts, expected)) is None:
            return None
        want = LANG_NAMES[expected]
        return (
            f"Your explanations are in {LANG_NAMES[got]}, but they must be in {want}. "
            f"Answer again with the same corrections, and write every explanation and the overall feedback in {want}."
        )

    return check


def clean_result(data: dict[str, Any]) -> dict[str, Any]:
    """Drop no-op 'errors' (original == correction), which small models sometimes emit."""
    errors = [e for e in data["errors"] if e["original"].strip() != e["correction"].strip()]
    return {**data, "errors": errors}


async def save_entry(request: Request, user: User, text: str, ev: Done) -> int:
    async with request.app.state.db.sessions() as s:
        entry = Entry(
            user_id=user.id,
            kind=EntryKind.write,
            input=text,
            output=ev.data,
            profile=ev.profile,
            model=ev.model,
            cached=ev.cached,
        )
        s.add(entry)
        await s.flush()
        for e in ev.data["errors"]:
            s.add(
                Mistake(
                    user_id=user.id,
                    entry_id=entry.id,
                    category=e["category"],
                    original=e["original"],
                    correction=e["correction"],
                    explanation=e["explanation"],
                )
            )
        await s.commit()
        return entry.id


@router.post("/write", response_class=EventSourceResponse)
async def write(body: WriteIn, request: Request, user: CurrentUser):
    """SSE: lt → queued* → delta* → retry? → done | error. See DESIGN.md §5.1."""
    text = body.text
    matches = await request.app.state.lt.check(text)
    yield sse("lt", {"available": matches is not None, "matches": [m.model_dump() for m in matches or []]})

    false_friends = find_false_friends(text)
    messages = build_messages(text, user.cefr_level, user.explain_lang, matches or [], false_friends)
    async for ev in request.app.state.llm.stream_json(
        task="write",
        prompt_version=prompt_version(),
        messages=messages,
        schema=WriteOut,
        cache_input={"text": text, "level": user.cefr_level, "lang": user.explain_lang},
        user=user,
        mode=body.mode,
        check=language_check(user.explain_lang),
    ):
        if isinstance(ev, Done):
            ev.data = clean_result(ev.data)
            entry_id = await save_entry(request, user, text, ev)
            extra = {
                "entry_id": entry_id,
                "diff": word_diff(text, ev.data["corrected"]),
                # Shown as fixed notes: the local model misses most false friends even with hints.
                "false_friends": [{k: v for k, v in asdict(ff).items() if k != "forms"} for ff in false_friends],
            }
            yield llm_event_to_sse(ev, extra)
        else:
            yield llm_event_to_sse(ev)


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
    q = select(Mistake).where(Mistake.user_id == user.id)
    if category:
        q = q.where(Mistake.category == category)
    rows = (await db.scalars(q.order_by(Mistake.created_at.desc(), Mistake.id.desc()).limit(limit))).all()
    items = [
        MistakeOut(
            id=m.id,
            entry_id=m.entry_id,
            category=ErrorCategory(m.category),
            original=m.original,
            correction=m.correction,
            explanation=m.explanation,
            created_at=m.created_at.isoformat(),
        )
        for m in rows
    ]
    return MistakesOut(counts=counts, items=items)
