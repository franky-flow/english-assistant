from functools import lru_cache
from typing import Any

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite+aiosqlite:///./dev.db"

    # Public URL prefix; the host nginx proxies /assistant/ to the web container.
    base_path: str = "/assistant"
    cookie_secure: bool = True
    session_days: int = 30

    local_llm_base_url: str = "http://ollama:11434/v1"
    local_llm_model: str = "gemma4-ea"
    # gemma4/qwen3.5 think by default, which costs minutes per request on this CPU.
    local_llm_extra: dict[str, Any] = Field(default_factory=lambda: {"reasoning_effort": "none"})
    local_llm_concurrency: int = 1
    local_llm_timeout_s: float = 180
    # Seconds between checks that the local model is resident in Ollama (0 disables). See llm/warmup.py.
    local_llm_keep_warm_s: float = 60

    cloud_llm_base_url: str = "https://openrouter.ai/api/v1"
    cloud_llm_api_key: str = ""
    cloud_llm_model: str = ""
    # OpenRouter's unified switch. The 2026-11-26 benchmark ran with reasoning off (fast, no quality loss).
    cloud_llm_extra: dict[str, Any] = Field(default_factory=lambda: {"reasoning": {"enabled": False}})
    cloud_llm_concurrency: int = 4
    cloud_llm_timeout_s: float = 90

    languagetool_url: str = "http://languagetool:8010"

    login_max_failures: int = 5
    login_window_s: int = 900

    @property
    def api_prefix(self) -> str:
        return f"{self.base_path.rstrip('/')}/api"

    @property
    def cloud_enabled(self) -> bool:
        return bool(self.cloud_llm_api_key and self.cloud_llm_model)


@lru_cache
def get_settings() -> Settings:
    return Settings()
