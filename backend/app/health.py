import asyncio
import time

import httpx
from fastapi import APIRouter, Request
from sqlalchemy import text

router = APIRouter()


async def _timed(coro) -> dict:
    start = time.monotonic()
    try:
        detail = await asyncio.wait_for(coro, timeout=3)
        return {"ok": True, "ms": int((time.monotonic() - start) * 1000), **(detail or {})}
    except Exception as e:  # noqa: BLE001 - health reports any failure
        return {"ok": False, "error": type(e).__name__}


@router.get("/health/live")
async def live():
    """Liveness for the container healthcheck: no dependencies."""
    return {"ok": True}


@router.get("/health")
async def health(request: Request):
    app = request.app
    s = app.state.settings
    http: httpx.AsyncClient = app.state.http

    async def db():
        async with app.state.db.sessions() as session:
            await session.execute(text("SELECT 1"))

    async def ollama():
        r = await http.get(f"{s.local_llm_base_url.rstrip('/')}/models")
        r.raise_for_status()
        models = [m["id"] for m in r.json().get("data", [])]
        return {
            "model": s.local_llm_model,
            "model_present": any(m.split(":")[0] == s.local_llm_model.split(":")[0] for m in models),
        }

    async def languagetool():
        r = await http.get(f"{s.languagetool_url.rstrip('/')}/v2/languages")
        r.raise_for_status()

    checks = dict(
        zip(
            ("db", "ollama", "languagetool"),
            await asyncio.gather(_timed(db()), _timed(ollama()), _timed(languagetool())),
            strict=True,
        )
    )
    checks["cloud"] = {"configured": s.cloud_enabled}
    gates = {name: {"active": g.active, "waiting": g.waiting} for name, g in app.state.llm.gates.items()}
    ok = all(c.get("ok", True) for c in checks.values())
    return {"ok": ok, "checks": checks, "llm_gates": gates}
