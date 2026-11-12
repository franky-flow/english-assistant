"""Map LLM events to the SSE wire events the frontend understands.

Event names: lt | queued | delta | retry | done | error  (see docs/DESIGN.md §8)
"""

from typing import Any

from fastapi.sse import ServerSentEvent

from app.llm.client import Delta, Done, Failed, LLMEvent, Queued, Retrying


def sse(event: str, data: Any) -> ServerSentEvent:
    return ServerSentEvent(event=event, data=data)


def llm_event_to_sse(ev: LLMEvent, done_extra: dict[str, Any] | None = None) -> ServerSentEvent:
    match ev:
        case Queued(position=p):
            return sse("queued", {"position": p})
        case Delta(text=t):
            return sse("delta", {"text": t})
        case Retrying(reason=r):
            return sse("retry", {"reason": r})
        case Done():
            meta = {
                "profile": ev.profile,
                "model": ev.model,
                "cached": ev.cached,
                "fallback_reason": ev.fallback_reason,
            }
            return sse("done", {"result": ev.data, "meta": meta, **(done_extra or {})})
        case Failed():
            return sse("error", {"message": ev.message, "profile": ev.profile, "fallback_reason": ev.fallback_reason})
    raise TypeError(f"unknown event {ev!r}")
