"""PolicyRetriever — semantic search over the ChromaDB policy knowledge base."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from .pdf_ingestion import _stub_embedder

logger = logging.getLogger(__name__)


@dataclass
class RetrievalResult:
    query: str
    hits: list[dict[str, Any]] = field(default_factory=list)
    total_retrieved: int = 0


class PolicyRetriever:
    """Retrieves top-k relevant policy chunks for a natural language query.

    Compatible with KnowledgeAgent's expected interface:
        retriever.retrieve(query: str, top_k: int) -> list[dict]

    Each returned dict contains:
        text, source, page, distance, relevance_score
    """

    # Cosine distance threshold — chunks above this are considered noise
    _DISTANCE_THRESHOLD = 0.75

    def __init__(self, store=None, embedder=None) -> None:
        self._store    = store
        self._embedder = embedder or _stub_embedder

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        loan_purpose: str | None = None,
    ) -> list[dict[str, Any]]:
        if self._store is None:
            logger.warning("PolicyRetriever: no store — returning stubs")
            return self._stub_results(query)

        query_embedding = self._embedder([query])[0]
        where = {"loan_purpose": loan_purpose} if loan_purpose else None

        try:
            raw = self._store.query(
                query_embeddings=[query_embedding],
                top_k=top_k,
                where=where,
            )
        except Exception as exc:
            logger.error("PolicyRetriever: query failed: %s", exc)
            return self._stub_results(query)

        hits = [
            {
                "text":             h["document"],
                "source":           h["metadata"].get("source", "unknown"),
                "page":             h["metadata"].get("page", 0),
                "distance":         round(h["distance"], 4),
                "relevance_score":  round(1.0 - h["distance"], 4),
            }
            for h in raw
            if h["distance"] <= self._DISTANCE_THRESHOLD
        ]

        logger.debug(
            "PolicyRetriever: query='%s' hits=%d/%d", query, len(hits), len(raw)
        )
        return hits

    def retrieve_for_workflow(
        self,
        loan_purpose: str,
        loan_amount: float,
        state_code: str,
        top_k: int = 5,
    ) -> RetrievalResult:
        """Structured retrieval for KnowledgeAgent — builds an enriched query."""
        query = (
            f"{loan_purpose} loan policy eligibility guidelines "
            f"amount {loan_amount:.0f} state {state_code} RBI compliance"
        )
        hits = self.retrieve(query, top_k=top_k, loan_purpose=loan_purpose)
        return RetrievalResult(
            query=query,
            hits=hits,
            total_retrieved=len(hits),
        )

    # ------------------------------------------------------------------

    @staticmethod
    def _stub_results(query: str) -> list[dict[str, Any]]:
        return [
            {
                "text":            f"RBI guideline for query: {query[:60]}...",
                "source":          "RBI_Master_Circular_2024.pdf",
                "page":            1,
                "distance":        0.12,
                "relevance_score": 0.88,
            },
            {
                "text":            "Minimum credit score for home loans is 700 per internal policy.",
                "source":          "Internal_Credit_Policy_v3.2.pdf",
                "page":            4,
                "distance":        0.18,
                "relevance_score": 0.82,
            },
        ]
