"""PostgreSQL plugin — audit trail, application store, human review queue."""
from __future__ import annotations

import json
import logging
import os
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Generator

logger = logging.getLogger(__name__)


@dataclass
class AuditRecord:
    record_id:           str
    timestamp_utc:       str
    pan_masked:          str
    loan_purpose:        str | None
    loan_amount:         float | None
    decision:            str | None
    approval_score:      float | None
    risk_score:          float | None
    fraud_score:         float | None
    compliance_score:    float | None
    hard_reject:         bool
    human_override:      bool
    agent_trace:         list[str] = field(default_factory=list)
    violations:          list[str] = field(default_factory=list)
    conditions:          list[str] = field(default_factory=list)
    created_at:          str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


# DDL executed once at startup
_DDL = """
CREATE TABLE IF NOT EXISTS audit_log (
    record_id        TEXT PRIMARY KEY,
    timestamp_utc    TIMESTAMPTZ NOT NULL,
    pan_masked       TEXT,
    loan_purpose     TEXT,
    loan_amount      NUMERIC,
    decision         TEXT,
    approval_score   NUMERIC,
    risk_score       NUMERIC,
    fraud_score      NUMERIC,
    compliance_score NUMERIC,
    hard_reject      BOOLEAN DEFAULT FALSE,
    human_override   BOOLEAN DEFAULT FALSE,
    agent_trace      JSONB,
    violations       JSONB,
    conditions       JSONB,
    created_at       TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS human_review_queue (
    review_id        TEXT PRIMARY KEY,
    created_at       TIMESTAMPTZ DEFAULT NOW(),
    resolved_at      TIMESTAMPTZ,
    pan_masked       TEXT,
    priority         TEXT,
    sla_hours        INT,
    triage_packet    JSONB,
    status           TEXT DEFAULT 'PENDING',
    reviewer         TEXT,
    decision         TEXT,
    notes            TEXT
);

CREATE TABLE IF NOT EXISTS application_log (
    application_id   TEXT PRIMARY KEY,
    created_at       TIMESTAMPTZ DEFAULT NOW(),
    workflow_status  TEXT,
    decision         TEXT,
    pan_masked       TEXT,
    loan_purpose     TEXT,
    loan_amount      NUMERIC,
    state_code       TEXT,
    full_state       JSONB
);
"""


class PostgreSQLPlugin:
    """Wraps psycopg2 for all persistence operations in the workflow.

    Connection is established lazily; DDL runs once on first connect.
    Provides the store interface expected by AuditAgent and HumanReviewWorkflow.
    """

    def __init__(self, dsn: str | None = None) -> None:
        self._dsn = dsn or os.getenv("DATABASE_URL", "")
        self._conn = None
        self._initialised = False

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------

    def connect(self) -> None:
        try:
            import psycopg2
            import psycopg2.extras
            self._conn = psycopg2.connect(self._dsn)
            self._conn.autocommit = False
            if not self._initialised:
                self._run_ddl()
                self._initialised = True
            logger.info("PostgreSQLPlugin: connected")
        except Exception as exc:
            logger.error("PostgreSQLPlugin: connection failed: %s", exc)
            self._conn = None

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    @contextmanager
    def _cursor(self) -> Generator:
        if self._conn is None:
            self.connect()
        if self._conn is None:
            raise RuntimeError("PostgreSQL unavailable")
        import psycopg2.extras
        cur = self._conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            yield cur
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise
        finally:
            cur.close()

    def _run_ddl(self) -> None:
        with self._cursor() as cur:
            cur.execute(_DDL)
        logger.info("PostgreSQLPlugin: schema initialised")

    # ------------------------------------------------------------------
    # AuditAgent store interface: .write(record: dict) -> str
    # ------------------------------------------------------------------

    def write(self, record: dict[str, Any]) -> str:
        sql = """
        INSERT INTO audit_log (
            record_id, timestamp_utc, pan_masked, loan_purpose, loan_amount,
            decision, approval_score, risk_score, fraud_score, compliance_score,
            hard_reject, human_override, agent_trace, violations, conditions
        ) VALUES (
            %(record_id)s, %(timestamp_utc)s, %(pan_masked)s, %(loan_purpose)s,
            %(loan_amount)s, %(decision)s, %(approval_score)s, %(risk_score)s,
            %(fraud_score)s, %(compliance_score)s, %(hard_reject)s,
            %(human_override)s, %(agent_trace)s, %(violations)s, %(conditions)s
        )
        ON CONFLICT (record_id) DO NOTHING
        """
        params = {**record}
        for key in ("agent_trace", "violations", "conditions"):
            params[key] = json.dumps(params.get(key, []))

        with self._cursor() as cur:
            cur.execute(sql, params)
        logger.debug("PostgreSQLPlugin: audit record %s written", record.get("record_id"))
        return record["record_id"]

    # ------------------------------------------------------------------
    # HumanReviewWorkflow store interface: .save(req) / .load(review_id)
    # ------------------------------------------------------------------

    def save(self, req) -> None:
        sql = """
        INSERT INTO human_review_queue (
            review_id, created_at, pan_masked, priority, sla_hours,
            triage_packet, status, resolved_at, reviewer, decision, notes
        ) VALUES (
            %(review_id)s, %(created_at)s, %(pan_masked)s, %(priority)s,
            %(sla_hours)s, %(triage_packet)s, %(status)s, %(resolved_at)s,
            %(reviewer)s, %(decision)s, %(notes)s
        )
        ON CONFLICT (review_id) DO UPDATE SET
            status      = EXCLUDED.status,
            resolved_at = EXCLUDED.resolved_at,
            reviewer    = EXCLUDED.reviewer,
            decision    = EXCLUDED.decision,
            notes       = EXCLUDED.notes
        """
        packet = req.triage_packet or {}
        with self._cursor() as cur:
            cur.execute(sql, {
                "review_id":     req.review_id,
                "created_at":    req.created_at,
                "pan_masked":    packet.get("applicant_ref", ""),
                "priority":      packet.get("priority"),
                "sla_hours":     packet.get("sla_hours"),
                "triage_packet": json.dumps(packet),
                "status":        req.status,
                "resolved_at":   req.resolved_at,
                "reviewer":      req.reviewer,
                "decision":      req.decision.value if req.decision else None,
                "notes":         req.notes,
            })

    def load(self, review_id: str):
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM human_review_queue WHERE review_id = %s", (review_id,)
            )
            row = cur.fetchone()
        if row is None:
            return None
        from governance.human_review import ReviewRequest
        return ReviewRequest(
            review_id=row["review_id"],
            created_at=str(row["created_at"]),
            triage_packet=json.loads(row["triage_packet"] or "{}"),
            status=row["status"],
            resolved_at=str(row["resolved_at"]) if row["resolved_at"] else None,
            reviewer=row["reviewer"],
            notes=row["notes"] or "",
        )

    # ------------------------------------------------------------------
    # Application log
    # ------------------------------------------------------------------

    def log_application(self, state: dict[str, Any]) -> None:
        import uuid
        app = state.get("validated_applicant", {})
        sql = """
        INSERT INTO application_log
            (application_id, workflow_status, decision, pan_masked,
             loan_purpose, loan_amount, state_code, full_state)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT DO NOTHING
        """
        pan = app.get("pan", "")
        masked = pan[:2] + "XXXXX" + pan[7:] if len(pan) == 10 else "XXXX"
        safe_state = {
            k: v for k, v in state.items()
            if k not in {"applicant", "validated_applicant"}
        }
        with self._cursor() as cur:
            cur.execute(sql, (
                str(uuid.uuid4()),
                state.get("workflow_status"),
                state.get("decision"),
                masked,
                app.get("loan_purpose"),
                app.get("loan_amount"),
                app.get("state_code"),
                json.dumps(safe_state, default=str),
            ))
