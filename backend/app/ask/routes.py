from fastapi import APIRouter, Request
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, Field, field_validator

from app.ask.schema import AskOut
from app.auth.deps import CurrentUser
from app.entries import stream_task
from app.llm import prompts
from app.models import EntryKind, Mode
from app.write.langcheck import LANG_NAMES, language_check

router = APIRouter()


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    mode: Mode | None = None

    @field_validator("question")
    @classmethod
    def normalize(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("question is empty")
        return v


def build_messages(question: str, level: str, lang: str) -> list[dict[str, str]]:
    _, tpl = prompts.load("ask")
    return [
        {"role": "system", "content": tpl.substitute(level=level, lang_name=LANG_NAMES[lang])},
        {"role": "user", "content": f"Question:\n<<<\n{question}\n>>>"},
    ]


@router.post("/ask", response_class=EventSourceResponse)
async def ask(body: AskIn, request: Request, user: CurrentUser):
    """SSE: queued* → delta* → retry? → done (entry_id) | error."""
    async for ev in stream_task(
        request,
        user,
        kind=EntryKind.ask,
        text=body.question,
        prompt_version=prompts.load("ask")[0],
        messages=build_messages(body.question, user.cefr_level, user.explain_lang),
        schema=AskOut,
        cache_input={"q": body.question.lower(), "level": user.cefr_level, "lang": user.explain_lang},
        mode=body.mode,
        check=language_check(user.explain_lang, lambda d: [d["answer_md"]]),
    ):
        yield ev
