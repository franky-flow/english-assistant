from datetime import timedelta

from pydantic import BaseModel
from sqlalchemy import select

from app.db import utcnow
from app.llm.client import Delta, Done, Failed, Retrying
from app.llm.schema import strict_json_schema
from app.models import LLMCall, Mode
from tests.conftest import AJAX, PREFIX, login, make_user, parse_sse


class Answer(BaseModel):
    reply: str
    note: str | None = None


async def run(app, user, mode=Mode.quick, text="hi"):
    return [
        ev
        async for ev in app.state.llm.stream_json(
            task="t",
            prompt_version="1",
            messages=[{"role": "user", "content": text}],
            schema=Answer,
            cache_input={"text": text},
            user=user,
            mode=mode,
        )
    ]


async def calls(app) -> list[LLMCall]:
    async with app.state.db.sessions() as s:
        return list((await s.scalars(select(LLMCall).order_by(LLMCall.id))).all())


def test_strict_schema_requires_all_fields_and_forbids_extras():
    schema = strict_json_schema(Answer)
    assert schema["required"] == ["reply", "note"]
    assert schema["additionalProperties"] is False


async def test_streams_deltas_then_done_and_records_call(app, backend):
    user = await make_user(app)
    backend.responses = [{"reply": "hello", "note": None}]
    events = await run(app, user)
    assert any(isinstance(e, Delta) for e in events)
    done = events[-1]
    assert isinstance(done, Done) and done.data == {"reply": "hello", "note": None}
    assert done.profile == "local" and not done.cached
    req = backend.calls[0]
    assert req["response_format"]["json_schema"]["strict"] is True
    assert req["extra_body"] == {"reasoning_effort": "none"}
    [call] = await calls(app)
    assert call.ok and call.tokens_in == 10 and not call.cache_hit


async def test_second_identical_request_hits_cache(app, backend):
    user = await make_user(app)
    backend.responses = [{"reply": "hello", "note": None}]
    await run(app, user)
    events = await run(app, user)
    assert len(events) == 1 and events[0].cached
    assert len(backend.calls) == 1
    assert [c.cache_hit for c in await calls(app)] == [False, True]


async def test_markdown_fences_are_tolerated(app, backend):
    user = await make_user(app)
    backend.responses = ['```json\n{"reply": "x", "note": null}\n```']
    assert isinstance((await run(app, user))[-1], Done)


async def test_invalid_output_retries_once_with_feedback(app, backend):
    user = await make_user(app)
    backend.responses = ['{"nope": 1}', {"reply": "fixed", "note": None}]
    events = await run(app, user)
    assert any(isinstance(e, Retrying) for e in events)
    assert events[-1].data["reply"] == "fixed"
    retry_msgs = backend.calls[1]["messages"]
    assert retry_msgs[-2]["role"] == "assistant" and "schema" in retry_msgs[-1]["content"]


async def test_two_invalid_outputs_fail_and_release_gate(app, backend):
    user = await make_user(app)
    backend.responses = ["not json", "still not json"]
    events = await run(app, user)
    assert isinstance(events[-1], Failed)
    assert app.state.llm.gates["local"].active == 0
    [call] = await calls(app)
    assert not call.ok and call.error


async def test_provider_exception_becomes_failed_event(app, backend):
    user = await make_user(app)
    backend.responses = [ConnectionError("boom")]
    events = await run(app, user)
    assert isinstance(events[-1], Failed) and "not reachable" in events[-1].message
    assert app.state.llm.gates["local"].active == 0


async def test_deep_requires_permission(app, backend):
    user = await make_user(app, cloud_allowed=False)
    backend.responses = [{"reply": "x", "note": None}]
    done = (await run(app, user, Mode.deep))[-1]
    assert done.profile == "local" and done.fallback_reason == "cloud_not_allowed"


async def test_deep_uses_cloud_when_allowed(app, backend):
    user = await make_user(app, cloud_allowed=True)
    backend.responses = [{"reply": "x", "note": None}]
    done = (await run(app, user, Mode.deep))[-1]
    assert done.profile == "cloud" and done.model == "test/cloud-model" and done.fallback_reason is None
    assert backend.calls[0]["extra_body"] == {"reasoning": {"enabled": False}}  # cloud default: reasoning off


async def test_deep_falls_back_when_quota_used(app, backend):
    user = await make_user(app, cloud_allowed=True, cloud_daily_limit=2)
    async with app.state.db.sessions() as s:
        for _ in range(2):
            s.add(LLMCall(user_id=user.id, task="t", profile="cloud", model="m", created_at=utcnow()))
        # yesterday's call doesn't count towards today's quota
        s.add(LLMCall(user_id=user.id, task="t", profile="cloud", model="m", created_at=utcnow() - timedelta(days=1)))
        await s.commit()
    assert await app.state.llm.cloud_calls_today(user.id) == 2
    backend.responses = [{"reply": "x", "note": None}]
    done = (await run(app, user, Mode.deep))[-1]
    assert done.profile == "local" and done.fallback_reason == "cloud_quota_exceeded"


async def test_deep_without_cloud_configured(settings, backend, tmp_path):
    from app.db import Base
    from app.main import create_app

    settings.cloud_llm_api_key = ""
    app = create_app(settings, llm_backend=backend)
    async with app.router.lifespan_context(app):
        async with app.state.db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        user = await make_user(app, cloud_allowed=True)
        backend.responses = [{"reply": "x", "note": None}]
        done = (await run(app, user, Mode.deep))[-1]
        assert done.fallback_reason == "cloud_not_configured"


async def test_admin_llm_test_endpoint_streams_sse(app, client, backend):
    await make_user(app, is_admin=True)
    await login(client)
    backend.responses = [{"reply": "Hola", "language": "Spanish"}]
    r = await client.post(f"{PREFIX}/admin/llm-test", json={"text": "hola"}, headers=AJAX)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(r.text)
    names = [n for n, _ in events]
    assert names[0] == "delta" and names[-1] == "done"
    assert events[-1][1]["result"] == {"reply": "Hola", "language": "Spanish"}
    assert events[-1][1]["meta"]["profile"] == "local"


async def test_admin_endpoint_forbidden_for_normal_users(app, client):
    await make_user(app)
    await login(client)
    r = await client.post(f"{PREFIX}/admin/llm-test", json={"text": "hola"}, headers=AJAX)
    assert r.status_code == 403
