"""Output Validation Hook — ensure response integrity before returning to caller."""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

_VALID_DECISIONS  = {"APPROVED", "REJECTED", "REFERRED"}
_VALID_STATUSES   = {"COMPLETED", "FAILED", "AWAITING_HUMAN"}
_REQUIRED_OUTPUTS = {"decision", "workflow_status", "audit_record_id"}


def output_validation_hook(state: dict[str, Any]) -> dict[str, Any]:
    """Validate the final state before it is serialised and returned to the API."""
    warnings: list[str] = []
    errors:   list[str] = []

    # Workflow must have a terminal status
    wf_status = state.get("workflow_status")
    if wf_status not in _VALID_STATUSES:
        errors.append(f"workflow_status '{wf_status}' is not a valid terminal state.")

    # Completed / human-awaiting workflows must have a decision
    if wf_status in {"COMPLETED", "AWAITING_HUMAN"}:
        decision = state.get("decision")
        if decision not in _VALID_DECISIONS:
            errors.append(f"decision '{decision}' is not valid for status '{wf_status}'.")

    # Audit record must exist for every non-FAILED run
    if wf_status != "FAILED" and not state.get("audit_record_id"):
        warnings.append("audit_record_id missing from completed workflow — audit gap detected.")

    # Approved loans must have conditions list (may be empty)
    if state.get("decision") == "APPROVED" and "conditions" not in state:
        warnings.append("APPROVED decision missing conditions list.")

    # Score bounds
    for score_field in ("risk_score", "fraud_score", "combined_risk", "approval_score"):
        val = state.get(score_field)
        if val is not None and not (0.0 <= float(val) <= 1.0):
            errors.append(f"Score '{score_field}={val}' is out of [0, 1] range.")

    # EMI sanity (must be positive when present)
    emi = state.get("emi")
    if emi is not None and float(emi) <= 0:
        warnings.append(f"EMI value {emi} is non-positive.")

    if errors:
        logger.error("OutputValidationHook: %d error(s): %s", len(errors), errors)
        # Don't hard-fail; flag and surface — callers decide on retry
        return {
            **state,
            "output_validation_errors": errors,
            "output_validation_warnings": warnings,
        }

    if warnings:
        logger.warning("OutputValidationHook: %d warning(s): %s", len(warnings), warnings)

    logger.debug("OutputValidationHook: passed")
    return {**state, "output_validation_warnings": warnings, "output_validation_errors": []}
