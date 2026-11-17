import json
import os
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from app.auth.security import hash_password
from app.config import Settings
from app.db import Base
from app.languagetool import LTMatch
from app.main import create_app
from app.models import User

PREFIX = "/assistant/api"
AJAX = {"X-Requested-With": "fetch"}


def chunk(content: str | None = None, usage: dict | None = None):
    choices = [] if content is None else [SimpleNamespace(delta=SimpleNamespace(content=content))]
    return SimpleNamespace(choices=choices, usage=SimpleNamespace(**usage, model_extra={}) if usage else None)


class FakeBackend:
    """Scripted LLM: each call pops the next response (a JSON-able object or raw string)."""

    def __init__(self, responses: list[Any] | None = None):
        self.responses = list(responses or [])
        self.calls: list[dict[str, Any]] = []

    async def stream(self, profile, **kwargs) -> AsyncIterator[Any]:
        self.calls.append({"profile": profile.name, **kwargs})
        if not self.responses:
            raise RuntimeError("FakeBackend: no scripted response left")
        resp = self.responses.pop(0)
        if isinstance(resp, Exception):
            raise resp
        text = resp if isinstance(resp, str) else json.dumps(resp)
        for i in range(0, len(text), 7):  # stream in small pieces like a real model
            yield chunk(text[i : i + 7])
        yield chunk(usage={"prompt_tokens": 10, "completion_tokens": len(text) // 4})


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        database_url=os.environ.get("TEST_DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path}/test.db"),
        cookie_secure=False,
        local_llm_base_url="http://ollama.invalid/v1",
        languagetool_url="http://lt.invalid",
        cloud_llm_api_key="test-key",
        cloud_llm_model="test/cloud-model",
    )


@pytest.fixture
def backend() -> FakeBackend:
    return FakeBackend()


@pytest.fixture
async def app(settings, backend):
    app = create_app(settings, llm_backend=backend)
    async with app.router.lifespan_context(app):
        async with app.state.db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        yield app


@pytest.fixture
async def client(app) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def make_user(app, username="alice", password="correct horse battery", **kw) -> User:
    async with app.state.db.sessions() as s:
        u = User(username=username, password_hash=hash_password(password), display_name=username.title(), **kw)
        s.add(u)
        await s.commit()
        await s.refresh(u)
        return u


async def login(client, username="alice", password="correct horse battery") -> httpx.Response:
    return await client.post(f"{PREFIX}/auth/login", json={"username": username, "password": password}, headers=AJAX)


def parse_sse(body: str) -> list[tuple[str, Any]]:
    events = []
    for block in body.strip().split("\n\n"):
        name, data = "message", None
        for line in block.splitlines():
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:].strip())
        if data is not None:
            events.append((name, data))
    return events


class FakeLT:
    def __init__(self, matches: list[LTMatch] | None):
        self.matches = matches
        self.calls: list[str] = []

    async def check(self, text: str) -> list[LTMatch] | None:
        self.calls.append(text)
        return self.matches


LT_MATCH = LTMatch(
    offset=2,
    length=8,
    message="Did you mean 'I agree'?",
    replacements=["agree"],
    rule_id="BE_AGREE",
    category="GRAMMAR",
)


@pytest.fixture
def lt(app) -> FakeLT:
    app.state.lt = FakeLT([LT_MATCH])
    return app.state.lt
