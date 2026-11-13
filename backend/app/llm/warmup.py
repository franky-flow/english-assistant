"""Keep the local model resident in Ollama.

OLLAMA_KEEP_ALIVE=-1 only holds a model once something has loaded it. After a reboot or an Ollama
restart nothing is loaded, and the first user request would pay the ~100 s cold load. The one-shot
ollama-init container doesn't rerun on reboot, so the API (restart: unless-stopped) does this instead.
"""

import asyncio
import logging

import httpx

log = logging.getLogger(__name__)


def native_base_url(openai_base_url: str) -> str:
    base = openai_base_url.rstrip("/")
    return base.removesuffix("/v1")


def _is_loaded(ps: dict, model: str) -> bool:
    for m in ps.get("models") or []:
        name = m.get("name") or m.get("model") or ""
        if name == model or name.startswith(f"{model}:"):
            return True
    return False


async def ensure_loaded(client: httpx.AsyncClient, base_url: str, model: str) -> bool:
    """Return True if a load was triggered. Raises httpx errors to the caller."""
    r = await client.get(f"{base_url}/api/ps")
    r.raise_for_status()
    if _is_loaded(r.json(), model):
        return False
    log.info("local model %s not loaded; loading", model)
    # An empty prompt loads the model without generating anything.
    r = await client.post(f"{base_url}/api/generate", json={"model": model, "keep_alive": -1})
    r.raise_for_status()
    log.info("local model %s loaded", model)
    return True


async def keep_warm(base_url: str, model: str, interval_s: float) -> None:
    async with httpx.AsyncClient(timeout=httpx.Timeout(10, read=300)) as client:
        while True:
            try:
                await ensure_loaded(client, base_url, model)
            except (httpx.HTTPError, ValueError) as e:
                log.warning("keep-warm for %s failed: %s", model, e)
            await asyncio.sleep(interval_s)
