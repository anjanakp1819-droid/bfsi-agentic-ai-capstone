"""AuditTrail — append-only structured log for full decision traceability."""
from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import datetime, timezone
from dataclasses import asdict, dataclass, field
from typing import Any

from .tracer import span as otel_span

logger = logging.getLogger(__name__)


@dataclass
class TrailEntry:
    entry_id:      str
    timestamp_utc: str
    event_type:    str          # WORKFLOW_START | AGENT_RUN | HOOK_RUN | DECISION | OVERRIDE
    agent:         str
    status:        str
    workflow_id:   str
    details:       dict[str, Any] = field(default_factory=dict)


class AuditTrail:
    """Thread-safe append-only trail of every significant workflow event.

    In production, entries are shipped to the PostgreSQL `audit_log` table
    via an injected `sink` callable.  Without a sink, entries are kept
    in-memory and logged to stdout.
    """

    def __init__(self, sink=None) -> None:
        self._sink   = sink
        self._lock   = threading.Lock()
        self._entries: list[TrailEntry] = []

    # ------------------------------------------------------------------
    # Append
    # ------------------------------------------------------------------

    def log_workflow_start(self, workflow_id: str, applicant_ref: str, loan_purpose: str) -> None:
        self._append(TrailEntry(
            entry_id=str(uuid.uuid4()),
            timestamp_utc=_now(),
            event_type="WORKFLOW_START",
            agent="WorkflowRunner",
            status="RUNNING",
            workflow_id=workflow_id,
            details={"applicant_ref": applicant_ref, "loan_purpose": loan_purpose},
        ))

    def log_agent_run(
        self,
        workflow_id: str,
        agent_name: str,
        status: str,
        duration_ms: float,
        errors: list[str] | None = None,
    ) -> None:
        self._append(TrailEntry(
            entry_id=str(uuid.uuid4()),
            timestamp_utc=_now(),
            event_type="AGENT_RUN",
            agent=agent_name,
            status=status,
            workflow_id=workflow_id,
            details={"duration_ms": duration_ms, "errors": errors or []},
        ))

    def log_hook_run(self, workflow_id: str, hook_name: str, phase: str, passed: bool) -> None:
        self._append(TrailEntry(
            entry_id=str(uuid.uuid4()),
            timestamp_utc=_now(),
            event_type="HOOK_RUN",
            agent=hook_name,
            status="PASS" if passed else "FAIL",
            workflow_id=workflow_id,
            details={"phase": phase},
        ))

    def log_decision(
        self,
        workflow_id: str,
        decision: str,
        approval_score: float | None,
        risk_score: float,
        fraud_score: float,
        conditions: list[str],
    ) -> None:
        with otel_span("audit.decision", attributes={
            "decision":       decision,
            "approval_score": str(approval_score),
            "risk_score":     str(risk_score),
            "workflow_id":    workflow_id,
        }):
            self._append(TrailEntry(
                entry_id=str(uuid.uuid4()),
                timestamp_utc=_now(),
                event_type="DECISION",
                agent="DecisionAgent",
                status=decision,
                workflow_id=workflow_id,
                details={
                    "approval_score": approval_score,
                    "risk_score":     risk_score,
                    "fraud_score":    fraud_score,
                    "conditions":     conditions,
                },
            ))

    def log_human_override(
        self,
        workflow_id: str,
        reviewer: str,
        original_decision: str,
        override_decision: str,
        notes: str,
    ) -> None:
        self._append(TrailEntry(
            entry_id=str(uuid.uuid4()),
            timestamp_utc=_now(),
            event_type="OVERRIDE",
            agent=reviewer,
            status=override_decision,
            workflow_id=workflow_id,
            details={
                "original_decision":  original_decision,
                "override_decision":  override_decision,
                "notes":              notes,
            },
        ))

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------

    def entries_for(self, workflow_id: str) -> list[TrailEntry]:
        with self._lock:
            return [e for e in self._entries if e.workflow_id == workflow_id]

    def all_entries(self) -> list[TrailEntry]:
        with self._lock:
            return list(self._entries)

    def to_dict_list(self, workflow_id: str = "") -> list[dict]:
        entries = self.entries_for(workflow_id) if workflow_id else self.all_entries()
        return [asdict(e) for e in entries]

    # ------------------------------------------------------------------

    def _append(self, entry: TrailEntry) -> None:
        with self._lock:
            self._entries.append(entry)

        log_line = json.dumps(asdict(entry), default=str)
        logger.info("AuditTrail: %s", log_line)

        if self._sink:
            try:
                self._sink(asdict(entry))
            except Exception as exc:
                logger.error("AuditTrail: sink write failed: %s", exc)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
