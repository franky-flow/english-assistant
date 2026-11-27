from typing import Any, Literal

from fastapi import APIRouter, Request
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, Field, field_validator

from app.auth.deps import CurrentUser
from app.entries import stream_task
from app.llm import prompts
from app.models import EntryKind, Mode
from app.translate.schema import TranslateOut
from app.write.langcheck import LANG_NAMES, detect, language_check

router = APIRouter()

DIRECTION_RULES = {
    "auto": "First decide whether the text is Spanish or English, then translate it into the other language.",
    "es-en": "The text is Spanish; translate it into English.",
    "en-es": "The text is English; translate it into Spanish.",
}


class TranslateIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    direction: Literal["auto", "es-en", "en-es"] = "auto"
    mode: Mode | None = None

    @field_validator("text")
    @classmethod
    def normalize(cls, v: str) -> str:
        # Keep line breaks (the translation keeps them too), tidy the spaces inside each line.
        lines = [" ".join(line.split()) for line in v.strip().splitlines()]
        v = "\n".join(lines).strip()
        if not v:
            raise ValueError("text is empty")
        return v


def build_messages(text: str, direction: str, level: str, lang: str) -> list[dict[str, str]]:
    _, tpl = prompts.load("translate")
    system = tpl.substitute(level=level, lang_name=LANG_NAMES[lang], direction_rule=DIRECTION_RULES[direction])
    return [{"role": "system", "content": system}, {"role": "user", "content": f"Text:\n<<<\n{text}\n>>>"}]


def make_check(lang: str):
    notes_check = language_check(lang, lambda d: d["notes"] + [a["note"] for a in d["alternatives"]])

    def check(d: dict[str, Any]) -> str | None:
        target = "en" if d["direction"] == "es-en" else "es"
        if (got := detect(d["translation"])) and got != target:
            return (
                f"The translation is in {LANG_NAMES[got]}, but it must be in {LANG_NAMES[target]}. "
                "Answer again and translate the text."
            )
        return notes_check(d)

    return check


@router.post("/translate", response_class=EventSourceResponse)
async def translate(body: TranslateIn, request: Request, user: CurrentUser):
    """SSE: queued* → delta* → retry? → done (entry_id) | error."""
    async for ev in stream_task(
        request,
        user,
        kind=EntryKind.translate,
        text=body.text,
        prompt_version=prompts.load("translate")[0],
        messages=build_messages(body.text, body.direction, user.cefr_level, user.explain_lang),
        schema=TranslateOut,
        cache_input={"t": body.text, "dir": body.direction, "level": user.cefr_level, "lang": user.explain_lang},
        mode=body.mode,
        check=make_check(user.explain_lang),
    ):
        yield ev
