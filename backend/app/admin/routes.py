from fastapi import APIRouter, Request
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, Field

from app.auth.deps import AdminUser
from app.models import Mode
from app.sse import llm_event_to_sse

router = APIRouter(prefix="/admin")


class LLMTestIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    mode: Mode = Mode.quick


class LLMTestOut(BaseModel):
    reply: str
    language: str


@router.post("/llm-test", response_class=EventSourceResponse)
async def llm_test(body: LLMTestIn, request: Request, user: AdminUser):
    """End-to-end check of routing, queueing, structured output and streaming."""
    messages = [
        {
            "role": "system",
            "content": "Reply briefly to the user and say which language they wrote in. Answer as JSON.",
        },
        {"role": "user", "content": body.text},
    ]
    async for ev in request.app.state.llm.stream_json(
        task="llm_test",
        prompt_version="1",
        messages=messages,
        schema=LLMTestOut,
        cache_input={"text": body.text},
        user=user,
        mode=body.mode,
    ):
        yield llm_event_to_sse(ev)
