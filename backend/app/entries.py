"""Shared plumbing for the LLM features: stream one task as SSE and save the answer as a history entry."""

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from fastapi import Request
from fastapi.sse import ServerSentEvent
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.client import Done
from app.models import Entry, EntryKind, Mode, User
from app.sse import llm_event_to_sse

# Called inside the save transaction (after the entry has an id); returns extra fields for the done event.
OnSave = Callable[[AsyncSession, Entry], Awaitable[dict[str, Any]]]


async def save_entry(request: Request, user: User, kind: EntryKind, text: str, ev: Done, on_save: OnSave | None):
    async with request.app.state.db.sessions() as s:
        entry = Entry(
            user_id=user.id,
            kind=kind,
            input=text,
            output=ev.data,
            profile=ev.profile,
            model=ev.model,
            cached=ev.cached,
        )
        s.add(entry)
        await s.flush()
        extra = await on_save(s, entry) if on_save else {}
        await s.commit()
        return entry.id, extra


async def stream_task(
    request: Request,
    user: User,
    *,
    kind: EntryKind,
    text: str,
    prompt_version: str,
    messages: list[dict[str, str]],
    schema: type[BaseModel],
    cache_input: dict[str, Any],
    mode: Mode | None,
    check: Callable[[dict[str, Any]], str | None] | None = None,
    clean: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    on_save: OnSave | None = None,
    done_extra: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> AsyncIterator[ServerSentEvent]:
    """SSE: queued* → delta* → retry? → done (with entry_id) | error."""
    async for ev in request.app.state.llm.stream_json(
        task=kind.value,
        prompt_version=prompt_version,
        messages=messages,
        schema=schema,
        cache_input=cache_input,
        user=user,
        mode=mode,
        check=check,
    ):
        if isinstance(ev, Done):
            if clean:
                ev.data = clean(ev.data)
            entry_id, extra = await save_entry(request, user, kind, text, ev, on_save)
            yield llm_event_to_sse(ev, {"entry_id": entry_id, **extra, **(done_extra(ev.data) if done_extra else {})})
        else:
            yield llm_event_to_sse(ev)
