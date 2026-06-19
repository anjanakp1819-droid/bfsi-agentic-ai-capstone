"""Human Review Workflow — manages manual underwriter override lifecycle."""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class ReviewDecision(str, Enum):
    APPROVE  = "APPROVE"
    REJECT   = "REJECT"
    DEFER    = "DEFER"      # needs more information


@dataclass
class ReviewRequest:
    review_id: str
    created_at: str
    triage_packet: dict[str, Any]
    status: str = "PENDING"     # PENDING | RESOLVED | DEFERRED
    resolved_at: str | None = None
    reviewer: str | None = None
    decision: ReviewDecision | None = None
    notes: str = ""


@dataclass
class ReviewResult:
    review_id: str
    decision: ReviewDecision
    final_loan_decision: str    # APPROVED | REJECTED
    reviewer: str
    notes: str
    timestamp_utc: str
    override_applied: bool


class HumanReviewWorkflow:
    """Manages the full lifecycle of a human override request.

    In production the store would be a PostgreSQL table; an injected
    `store` implementing `.save(req)` and `.load(review_id)` is used.
    Falls back to an in-memory dict for dev/test.
    """

    def __init__(self, store=None) -> None:
        self._store = store
        self._mem: dict[str, ReviewRequest] = {}

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------

    def create_review(self, triage_packet: dict[str, Any]) -> ReviewRequest:
        review_id = str(uuid.uuid4())
        req = ReviewRequest(
            review_id=review_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            triage_packet=triage_packet,
        )
        self._save(req)
        logger.info(
            "HumanReview: created review_id=%s priority=%s",
            review_id, triage_packet.get("priority"),
        )
        return req

    # ------------------------------------------------------------------
    # Resolve
    # ------------------------------------------------------------------

    def resolve(
        self,
        review_id: str,
        reviewer: str,
        decision: ReviewDecision,
        notes: str = "",
    ) -> ReviewResult:
        req = self._load(review_id)
        if req is None:
            raise ValueError(f"Review {review_id} not found.")
        if req.status == "RESOLVED":
            raise ValueError(f"Review {review_id} already resolved.")

        req.status      = "RESOLVED"
        req.resolved_at = datetime.now(timezone.utc).isoformat()
        req.reviewer    = reviewer
        req.decision    = decision
        req.notes       = notes
        self._save(req)

        final = (
            "APPROVED" if decision == ReviewDecision.APPROVE
            else "REJECTED"
        )
        result = ReviewResult(
            review_id=review_id,
            decision=decision,
            final_loan_decision=final,
            reviewer=reviewer,
            notes=notes,
            timestamp_utc=req.resolved_at,
            override_applied=True,
        )
        logger.info(
            "HumanReview: resolved review_id=%s by=%s decision=%s",
            review_id, reviewer, decision,
        )
        return result

    # ------------------------------------------------------------------
    # Apply override back into workflow state
    # ------------------------------------------------------------------

    @staticmethod
    def apply_override(state: dict[str, Any], result: ReviewResult) -> dict[str, Any]:
        """Merge the reviewer's decision into the final workflow state."""
        return {
            **state,
            "decision":        result.final_loan_decision,
            "human_override":  True,
            "override_by":     result.reviewer,
            "human_decision":  result.decision,
            "awaiting_human_review": False,
            "workflow_status": "COMPLETED",
            "reasons": state.get("reasons", []) + [
                f"Human override by {result.reviewer}: {result.decision}. {result.notes}"
            ],
        }

    # ------------------------------------------------------------------

    def _save(self, req: ReviewRequest) -> None:
        if self._store:
            self._store.save(req)
        else:
            self._mem[req.review_id] = req

    def _load(self, review_id: str) -> ReviewRequest | None:
        if self._store:
            return self._store.load(review_id)
        return self._mem.get(review_id)
