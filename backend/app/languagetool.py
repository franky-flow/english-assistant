"""LanguageTool client: the instant, rule-based first pass of Write (DESIGN.md §5.1)."""

import logging
from typing import Any

import httpx
from pydantic import BaseModel

log = logging.getLogger(__name__)


class LTMatch(BaseModel):
    offset: int
    length: int
    message: str
    replacements: list[str]
    rule_id: str
    category: str  # LanguageTool's own category id (TYPOS, GRAMMAR, ...), not our taxonomy


class LanguageTool:
    def __init__(self, http: httpx.AsyncClient, base_url: str, language: str = "en-US", mother_tongue: str = "es"):
        self.http = http
        self.url = base_url.rstrip("/") + "/v2/check"
        self.language = language
        self.mother_tongue = mother_tongue

    async def check(self, text: str) -> list[LTMatch] | None:
        """Matches for `text`, or None if LanguageTool is unavailable (Write still works without it)."""
        try:
            r = await self.http.post(
                self.url,
                data={"text": text, "language": self.language, "motherTongue": self.mother_tongue},
            )
            r.raise_for_status()
            return [_match(m) for m in r.json().get("matches", [])]
        except (httpx.HTTPError, ValueError, KeyError) as e:
            log.warning("languagetool unavailable: %s", e)
            return None


def _match(m: dict[str, Any]) -> LTMatch:
    rule = m.get("rule") or {}
    return LTMatch(
        offset=m["offset"],
        length=m["length"],
        message=m.get("message", ""),
        replacements=[r["value"] for r in (m.get("replacements") or [])[:3]],
        rule_id=rule.get("id", ""),
        category=(rule.get("category") or {}).get("id", ""),
    )
