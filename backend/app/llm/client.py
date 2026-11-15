"""One OpenAI-compatible client for both Ollama (local) and OpenRouter (cloud)."""

import hashlib
import json
import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing
from dataclasses import dataclass, field
from datetime import datetime
from datetime import time as dtime
from typing import Any, Protocol

from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.db import utcnow
from app.llm.gate import Gate
from app.llm.schema import clean_json_text, strict_json_schema
from app.models import LLMCache, LLMCall, Mode, User

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Profile:
    name: str  # "local" | "cloud"
    base_url: str
    api_key: str
    model: str
    timeout_s: float
    concurrency: int
    extra: dict[str, Any] = field(default_factory=dict)


# --- events streamed to the caller -------------------------------------------------------------


@dataclass
class Queued:
    position: int


@dataclass
class Delta:
    text: str


@dataclass
class Retrying:
    reason: str


@dataclass
class Done:
    data: dict[str, Any]
    profile: str
    model: str
    cached: bool
    fallback_reason: str | None = None


@dataclass
class Failed:
    message: str
    profile: str
    fallback_reason: str | None = None


LLMEvent = Queued | Delta | Retrying | Done | Failed


class ChatBackend(Protocol):
    """The part of AsyncOpenAI we use; tests substitute a fake."""

    def stream(self, profile: Profile, **kwargs: Any) -> AsyncIterator[Any]: ...


class OpenAIBackend:
    def __init__(self, profiles: dict[str, Profile]):
        self._clients = {
            name: AsyncOpenAI(base_url=p.base_url, api_key=p.api_key or "none", timeout=p.timeout_s, max_retries=0)
            for name, p in profiles.items()
        }

    async def stream(self, profile: Profile, **kwargs: Any) -> AsyncIterator[Any]:
        response = await self._clients[profile.name].chat.completions.create(stream=True, **kwargs)
        async for chunk in response:
            yield chunk


def cache_key(task: str, prompt_version: str, model: str, cache_input: dict[str, Any]) -> str:
    payload = json.dumps(
        {"task": task, "v": prompt_version, "model": model, "input": cache_input},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def profiles_from_settings(s: Settings) -> dict[str, Profile]:
    profiles = {
        "local": Profile(
            "local",
            s.local_llm_base_url,
            "ollama",
            s.local_llm_model,
            s.local_llm_timeout_s,
            s.local_llm_concurrency,
            s.local_llm_extra,
        )
    }
    if s.cloud_enabled:
        profiles["cloud"] = Profile(
            "cloud",
            s.cloud_llm_base_url,
            s.cloud_llm_api_key,
            s.cloud_llm_model,
            s.cloud_llm_timeout_s,
            s.cloud_llm_concurrency,
            s.cloud_llm_extra,
        )
    return profiles


class LLMService:
    def __init__(
        self,
        profiles: dict[str, Profile],
        sessions: async_sessionmaker[AsyncSession],
        backend: ChatBackend | None = None,
        temperature: float = 0.2,
    ):
        self.profiles = profiles
        self.sessions = sessions
        self.backend = backend or OpenAIBackend(profiles)
        self.gates = {name: Gate(p.concurrency) for name, p in profiles.items()}
        self.temperature = temperature

    # --- routing ---------------------------------------------------------------------------------

    async def choose_profile(self, user: User, mode: Mode) -> tuple[Profile, str | None]:
        """Return the profile to use and, if 'deep' was downgraded to local, why."""
        local = self.profiles["local"]
        if mode != Mode.deep:
            return local, None
        cloud = self.profiles.get("cloud")
        if cloud is None:
            return local, "cloud_not_configured"
        if not user.cloud_allowed:
            return local, "cloud_not_allowed"
        if await self.cloud_calls_today(user.id) >= user.cloud_daily_limit:
            return local, "cloud_quota_exceeded"
        return cloud, None

    async def cloud_calls_today(self, user_id: int) -> int:
        start = datetime.combine(utcnow().date(), dtime.min, tzinfo=utcnow().tzinfo)
        async with self.sessions() as s:
            return (
                await s.scalar(
                    select(func.count(LLMCall.id)).where(
                        LLMCall.user_id == user_id,
                        LLMCall.profile == "cloud",
                        LLMCall.cache_hit.is_(False),
                        LLMCall.created_at >= start,
                    )
                )
                or 0
            )

    # --- main entry point ------------------------------------------------------------------------

    async def stream_json(
        self,
        *,
        task: str,
        prompt_version: str,
        messages: list[dict[str, str]],
        schema: type[BaseModel],
        cache_input: dict[str, Any],
        user: User,
        mode: Mode | None = None,
        check: Callable[[dict[str, Any]], str | None] | None = None,
    ) -> AsyncIterator[LLMEvent]:
        """Stream one structured answer.

        `check` runs on schema-valid output; if it returns a message, the model gets that message
        as feedback and one retry (shared with the schema retry). An answer that still fails is returned
        but not cached.
        """
        profile, fallback = await self.choose_profile(user, mode or Mode(user.default_mode))
        key = cache_key(task, prompt_version, profile.model, cache_input)

        if (cached := await self._cache_get(key)) is not None:
            await self._record(user.id, task, profile, cache_hit=True)
            yield Done(cached, profile.name, profile.model, cached=True, fallback_reason=fallback)
            return

        gate = self.gates[profile.name]
        async with aclosing(gate.wait_turn()) as positions:
            async for position in positions:
                yield Queued(position)

        started = time.monotonic()
        usage: Any = None
        try:
            msgs = list(messages)
            problem: str | None = None
            for attempt in range(2):
                text_parts: list[str] = []
                async for chunk in self.backend.stream(
                    profile,
                    model=profile.model,
                    messages=msgs,
                    temperature=self.temperature,
                    stream_options={"include_usage": True},
                    response_format={
                        "type": "json_schema",
                        "json_schema": {"name": task, "schema": strict_json_schema(schema), "strict": True},
                    },
                    extra_body=profile.extra or None,
                ):
                    if getattr(chunk, "usage", None):
                        usage = chunk.usage
                    for choice in getattr(chunk, "choices", None) or []:
                        if piece := getattr(choice.delta, "content", None):
                            text_parts.append(piece)
                            yield Delta(piece)
                text = clean_json_text("".join(text_parts))
                try:
                    data = schema.model_validate_json(text).model_dump(mode="json")
                except ValidationError as e:
                    if attempt == 1:
                        raise
                    log.warning("task=%s profile=%s invalid output, retrying: %s", task, profile.name, e)
                    yield Retrying("invalid_output")
                    msgs = [
                        *messages,
                        {"role": "assistant", "content": text},
                        {
                            "role": "user",
                            "content": "Your previous answer did not match the JSON schema "
                            f"({e.error_count()} errors: {e.errors()[0]['msg']}). "
                            "Answer again with only valid JSON matching the schema.",
                        },
                    ]
                    continue
                problem = check(data) if check else None
                if problem is None:
                    break
                if attempt == 1:
                    # A valid answer with a soft problem beats an error: keep it.
                    log.warning("task=%s profile=%s check still failing after retry: %s", task, profile.name, problem)
                    break
                log.warning("task=%s profile=%s check failed, retrying: %s", task, profile.name, problem)
                yield Retrying("check_failed")
                msgs = [*messages, {"role": "assistant", "content": text}, {"role": "user", "content": problem}]
        except Exception as e:  # noqa: BLE001 - any provider/validation failure becomes an error event
            log.exception("task=%s profile=%s failed", task, profile.name)
            await self._record(user.id, task, profile, usage=usage, started=started, ok=False, error=repr(e)[:500])
            yield Failed(_public_error(e), profile.name, fallback)
            return
        finally:
            gate.release()

        if problem is None:  # don't pin an answer that still failed its check
            await self._cache_put(key, task, data)
        await self._record(user.id, task, profile, usage=usage, started=started)
        yield Done(data, profile.name, profile.model, cached=False, fallback_reason=fallback)

    # --- persistence -----------------------------------------------------------------------------

    async def _cache_get(self, key: str) -> dict[str, Any] | None:
        async with self.sessions() as s:
            row = await s.get(LLMCache, key)
            if row is None:
                return None
            row.hits += 1
            await s.commit()
            return row.output

    async def _cache_put(self, key: str, task: str, data: dict[str, Any]) -> None:
        async with self.sessions() as s:
            await s.merge(LLMCache(key=key, task=task, output=data, created_at=utcnow(), hits=0))
            await s.commit()

    async def _record(
        self,
        user_id: int | None,
        task: str,
        profile: Profile,
        *,
        usage: Any = None,
        started: float | None = None,
        cache_hit: bool = False,
        ok: bool = True,
        error: str | None = None,
    ) -> None:
        extra = getattr(usage, "model_extra", None) or {}
        async with self.sessions() as s:
            s.add(
                LLMCall(
                    user_id=user_id,
                    task=task,
                    profile=profile.name,
                    model=profile.model,
                    tokens_in=getattr(usage, "prompt_tokens", None),
                    tokens_out=getattr(usage, "completion_tokens", None),
                    latency_ms=int((time.monotonic() - started) * 1000) if started else None,
                    cost_usd=extra.get("cost"),  # OpenRouter reports cost in usage
                    cache_hit=cache_hit,
                    ok=ok,
                    error=error,
                    created_at=utcnow(),
                )
            )
            await s.commit()


def _public_error(e: Exception) -> str:
    if isinstance(e, ValidationError):
        return "The model returned an invalid answer twice. Try again or rephrase."
    name = type(e).__name__
    if "Timeout" in name:
        return "The model took too long to answer. Try again in a moment."
    if "Connection" in name:
        return "The language model is not reachable right now."
    return "The language model failed to answer."
