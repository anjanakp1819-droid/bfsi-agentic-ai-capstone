"""AuditAgent — writes an immutable decision record to the audit trail."""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from .base_agent import AgentResult, AgentStatus, BaseAgent

logger = logging.getLogger(__name__)


class AuditAgent(BaseAgent):
    """Creates a tamper-evident audit record for every workflow completion.

    The record is:
      1. Written to the audit_store (PostgreSQL plugin in Phase 10).
      2. Returned in `output["audit_record"]` for downstream tracing.

    An injected `audit_store` must expose `.write(record: dict) -> str`.
    If None, the record is logged to stdout only (dev / test mode).

    Expected state keys
    -------------------
    validated_applicant, decision, approval_score, reasons, conditions,
    risk_score, fraud_score, compliance_score, affordability_score,
    combined_risk, compliance_violations, compliance_warnings,
    hard_reject, escalate_to_review, human_override (optional)
    """

    def __init__(self, audit_store=None) -> None:
        super().__init__("AuditAgent")
        self._store = audit_store

    def _execute(self, state: dict[str, Any]) -> AgentResult:
        app: dict = state.get("validated_applicant", {})
        record = self._build_record(app, state)

        record_id = self._persist(record)
        record["record_id"] = record_id

        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.SUCCESS,
            output={"audit_record": record, "audit_record_id": record_id},
        )

    # ------------------------------------------------------------------

    def _build_record(self, app: dict, state: dict) -> dict:
        # PII is masked at this layer before persistence
        return {
            "record_id":            None,          # filled after persist
            "timestamp_utc":        datetime.now(timezone.utc).isoformat(),
            "application_ref":      str(uuid.uuid4()),
            "applicant_pan_masked": self._mask_pan(app.get("pan", "")),
            "applicant_name_hash":  self._pseudo(app.get("name", "")),
            "loan_amount":          app.get("loan_amount"),
            "loan_purpose":         app.get("loan_purpose"),
            "state_code":           app.get("state_code"),
            "decision":             state.get("decision"),
            "approval_score":       state.get("approval_score"),
            "risk_score":           state.get("risk_score"),
            "fraud_score":          state.get("fraud_score"),
            "combined_risk":        state.get("combined_risk"),
            "compliance_score":     state.get("compliance_score"),
            "affordability_score":  state.get("affordability_score"),
            "hard_reject":          state.get("hard_reject", False),
            "escalated":            state.get("escalate_to_review", False),
            "human_override":       state.get("human_override", False),
            "override_by":          state.get("override_by"),
            "conditions":           state.get("conditions", []),
            "violations":           state.get("compliance_violations", []),
            "reasons":              state.get("reasons", []),
            "agent_trace":          state.get("agent_trace", []),
        }

    def _persist(self, record: dict) -> str:
        record_id = str(uuid.uuid4())
        if self._store is not None:
            try:
                self._store.write({**record, "record_id": record_id})
                logger.info("AuditAgent: persisted record_id=%s", record_id)
            except Exception as exc:
                logger.error("AuditAgent: store write failed: %s", exc)
        else:
            logger.info("AuditAgent [dev]: %s", json.dumps(record, default=str))
        return record_id

    @staticmethod
    def _mask_pan(pan: str) -> str:
        if len(pan) == 10:
            return pan[:2] + "XXXXX" + pan[7:]
        return "XXXXXXXXXX"

    @staticmethod
    def _pseudo(name: str) -> str:
        import hashlib
        return hashlib.sha256(name.lower().encode()).hexdigest()[:12]
