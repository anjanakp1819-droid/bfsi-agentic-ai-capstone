"""Audit Hook — structured entry/exit log for every workflow invocation."""
from __future__ import annotations

import json
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


def audit_hook(state: dict[str, Any]) -> dict[str, Any]:
    """Write a structured audit entry at workflow entry (pre) and exit (post).

    Differentiates phase by presence of `decision` in state:
      - No decision → entry log (pre-hook position)
      - Decision present → exit log (post-hook position)
    """
    is_exit = "decision" in state
    phase = "EXIT" if is_exit else "ENTRY"

    app    = state.get("applicant", state.get("validated_applicant", {}))
    pan    = app.get("pan", "UNKNOWN")
    masked = pan[:2] + "XXXXX" + pan[7:] if len(pan) == 10 else "XXXXXXXXXX"

    entry = {
        "audit_hook_id":    str(uuid.uuid4()),
        "timestamp_utc":    datetime.now(timezone.utc).isoformat(),
        "phase":            phase,
        "pan_masked":       masked,
        "loan_purpose":     app.get("loan_purpose"),
        "loan_amount":      app.get("loan_amount"),
        "workflow_status":  state.get("workflow_status"),
        "agent_trace":      state.get("agent_trace", []),
        "errors":           state.get("errors", []),
    }

    if is_exit:
        entry.update({
            "decision":         state.get("decision"),
            "approval_score":   state.get("approval_score"),
            "risk_score":       state.get("risk_score"),
            "fraud_score":      state.get("fraud_score"),
            "compliance_score": state.get("compliance_score"),
            "hard_reject":      state.get("hard_reject"),
            "human_override":   state.get("human_override"),
        })

    logger.info("AuditHook[%s]: %s", phase, json.dumps(entry, default=str))

    # Attach hook-level audit trail to state (doesn't overwrite AuditAgent record)
    hook_trail = list(state.get("hook_audit_trail", []))
    hook_trail.append(entry)
    return {**state, "hook_audit_trail": hook_trail}
