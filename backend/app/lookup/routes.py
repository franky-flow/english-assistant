from typing import Any, Literal

from fastapi import APIRouter, Request
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, Field, field_validator

from app.auth.deps import CurrentUser
from app.entries import stream_task
from app.llm import prompts
from app.lookup.schema import LookupOut
from app.models import EntryKind, Mode
from app.write.false_friends import FalseFriend, lookup_false_friends
from app.write.langcheck import LANG_NAMES, language_check

router = APIRouter()

DIRECTION_RULES = {
    "auto": "First decide whether the term is English or Spanish.",
    "en-es": "The term is English; translate it into Spanish.",
    "es-en": "The term is Spanish; translate it into English.",
}


class LookupIn(BaseModel):
    query: str = Field(min_length=1, max_length=100)
    direction: Literal["auto", "en-es", "es-en"] = "auto"
    mode: Mode | None = None

    @field_validator("query")
    @classmethod
    def normalize(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("query is empty")
        return v


def build_messages(query: str, direction: str, level: str, lang: str, ffs: list[FalseFriend]) -> list[dict[str, str]]:
    _, tpl = prompts.load("lookup")
    system = tpl.substitute(level=level, lang_name=LANG_NAMES[lang], direction_rule=DIRECTION_RULES[direction])
    user = f"Term: <<<{query}>>>"
    if ffs:
        user += "\n\nKnown false friends:\n" + "\n".join(
            f'- English "{ff.word}" means "{ff.means}"; Spanish "{ff.trap}" is "{ff.instead}" in English.' for ff in ffs
        )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _explanations(d: dict[str, Any]) -> list[str]:
    return [m["definition"] for m in d["meanings"]] + [f["note"] for f in d["false_friends"]] + [d["notes"] or ""]


@router.post("/lookup", response_class=EventSourceResponse)
async def lookup(body: LookupIn, request: Request, user: CurrentUser):
    """SSE: queued* → delta* → retry? → done (entry_id) | error."""
    query = body.query
    async for ev in stream_task(
        request,
        user,
        kind=EntryKind.lookup,
        text=query,
        prompt_version=prompts.load("lookup")[0],
        messages=build_messages(query, body.direction, user.cefr_level, user.explain_lang, lookup_false_friends(query)),
        schema=LookupOut,
        # Case-insensitive so "Library" and "library" share one cached answer.
        cache_input={"q": query.lower(), "dir": body.direction, "level": user.cefr_level, "lang": user.explain_lang},
        mode=body.mode,
        check=language_check(user.explain_lang, _explanations),
    ):
        yield ev
