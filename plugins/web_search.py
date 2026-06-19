"""Web Search plugin — regulatory news and borrower public-record lookups."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    query:   str
    hits:    list[dict[str, Any]] = field(default_factory=list)
    source:  str = "serper"
    cached:  bool = False


class WebSearchPlugin:
    """Wraps the Serper.dev Google Search API for regulatory lookups.

    Used by KnowledgeAgent for:
      - Latest RBI circulars / press releases
      - Borrower adverse-media screening
      - Company registration / director checks (MCA)

    Falls back to empty results when API key is absent (dev / offline).
    """

    _BASE_URL = "https://google.serper.dev/search"
    _MAX_RESULTS = 5

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key or os.getenv("SERPER_API_KEY", "")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def search(self, query: str, num: int | None = None) -> SearchResult:
        num = min(num or self._MAX_RESULTS, 10)

        if not self._api_key:
            logger.warning("WebSearchPlugin: no API key — returning empty results")
            return SearchResult(query=query)

        try:
            import httpx
            resp = httpx.post(
                self._BASE_URL,
                headers={"X-API-KEY": self._api_key, "Content-Type": "application/json"},
                json={"q": query, "num": num},
                timeout=10,
            )
            resp.raise_for_status()
            raw = resp.json()
            hits = self._parse(raw)
            logger.debug("WebSearchPlugin: query=%r hits=%d", query, len(hits))
            return SearchResult(query=query, hits=hits)
        except Exception as exc:
            logger.error("WebSearchPlugin: search failed: %s", exc)
            return SearchResult(query=query)

    def search_rbi_circulars(self, topic: str) -> SearchResult:
        query = f"site:rbi.org.in {topic} circular 2024"
        return self.search(query)

    def search_adverse_media(self, name: str, pan: str) -> SearchResult:
        # Never include full PAN in external search queries
        masked = pan[:5] + "XXXXX" if len(pan) >= 5 else "XXXXX"
        query = f'"{name}" fraud loan default RBI bank India -site:social'
        result = self.search(query)
        result.query = f"adverse_media:{masked}"   # mask PAN in stored query
        return result

    def search_company_registration(self, company_name: str) -> SearchResult:
        query = f"site:mca.gov.in OR site:zaubacorp.com \"{company_name}\" director"
        return self.search(query)

    # ------------------------------------------------------------------

    @staticmethod
    def _parse(raw: dict) -> list[dict[str, Any]]:
        hits = []
        for item in raw.get("organic", []):
            hits.append({
                "title":   item.get("title", ""),
                "url":     item.get("link", ""),
                "snippet": item.get("snippet", ""),
                "date":    item.get("date", ""),
            })
        return hits
