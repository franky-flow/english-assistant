import httpx

from app.llm.warmup import ensure_loaded, native_base_url


def _client(loaded: list[str], calls: list[tuple[str, str]]) -> httpx.AsyncClient:
    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, req.url.path))
        if req.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": n} for n in loaded]})
        if req.url.path == "/api/generate":
            return httpx.Response(200, json={"done": True})
        return httpx.Response(404)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_native_base_url():
    assert native_base_url("http://ollama:11434/v1") == "http://ollama:11434"
    assert native_base_url("http://ollama:11434/v1/") == "http://ollama:11434"


async def test_loads_when_missing():
    calls: list[tuple[str, str]] = []
    async with _client(["other:latest"], calls) as c:
        assert await ensure_loaded(c, "http://o", "gemma4-ea") is True
    assert calls == [("GET", "/api/ps"), ("POST", "/api/generate")]


async def test_noop_when_loaded():
    calls: list[tuple[str, str]] = []
    async with _client(["gemma4-ea:latest"], calls) as c:
        assert await ensure_loaded(c, "http://o", "gemma4-ea") is False
    assert calls == [("GET", "/api/ps")]
