import asyncio
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import APIRouter, FastAPI

from app.admin.routes import router as admin_router
from app.admin.users import router as admin_users_router
from app.ask.routes import router as ask_router
from app.auth.ratelimit import LoginRateLimiter
from app.auth.routes import router as auth_router
from app.cards.routes import router as cards_router
from app.config import Settings, get_settings
from app.content.routes import router as content_router
from app.csrf import RequireAjaxHeader
from app.db import Database
from app.health import router as health_router
from app.history.routes import router as history_router
from app.languagetool import LanguageTool
from app.llm.client import ChatBackend, LLMService, profiles_from_settings
from app.llm.warmup import keep_warm, native_base_url
from app.lookup.routes import router as lookup_router
from app.progress.routes import router as progress_router
from app.reviews.routes import router as reviews_router
from app.translate.routes import router as translate_router
from app.write.routes import router as write_router


def create_app(settings: Settings | None = None, llm_backend: ChatBackend | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # keep-warm polls every minute

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings
        app.state.db = Database(settings.database_url)
        app.state.llm = LLMService(profiles_from_settings(settings), app.state.db.sessions, backend=llm_backend)
        app.state.login_limiter = LoginRateLimiter(settings.login_max_failures, settings.login_window_s)
        app.state.http = httpx.AsyncClient(timeout=5)
        app.state.lt = LanguageTool(app.state.http, settings.languagetool_url)
        warm = None
        if llm_backend is None and settings.local_llm_keep_warm_s > 0:
            warm = asyncio.create_task(
                keep_warm(
                    native_base_url(settings.local_llm_base_url),
                    settings.local_llm_model,
                    settings.local_llm_keep_warm_s,
                )
            )
        yield
        if warm:
            warm.cancel()
        await app.state.http.aclose()
        await app.state.db.dispose()

    app = FastAPI(
        title="English Assistant",
        lifespan=lifespan,
        docs_url=f"{settings.api_prefix}/docs",
        openapi_url=f"{settings.api_prefix}/openapi.json",
        redoc_url=None,
    )
    api = APIRouter(prefix=settings.api_prefix)
    api.include_router(health_router)
    api.include_router(auth_router)
    api.include_router(admin_router)
    api.include_router(admin_users_router)
    for r in (
        write_router,
        lookup_router,
        ask_router,
        translate_router,
        cards_router,
        history_router,
        reviews_router,
        progress_router,
        content_router,
    ):
        api.include_router(r)
    app.include_router(api)
    app.add_middleware(RequireAjaxHeader, prefix=settings.api_prefix)
    return app


app = create_app()
