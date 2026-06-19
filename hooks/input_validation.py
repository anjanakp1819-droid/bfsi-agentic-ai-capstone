"""Input Validation Hook — schema, type, and range checks before graph entry."""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# Field spec: (type, min, max)  — min/max only for numeric fields
_FIELD_SPEC: dict[str, tuple] = {
    "name":                       (str,   None,          None),
    "pan":                        (str,   None,          None),
    "age":                        (int,   18,            80),
    "annual_income":              (float, 1.0,           1e9),
    "loan_amount":                (float, 10_000.0,      1e9),
    "property_value":             (float, 10_000.0,      1e10),
    "employment_tenure_months":   (int,   0,             600),
    "loan_purpose":               (str,   None,          None),
    "state_code":                 (str,   None,          None),
    "kyc_verified":               (bool,  None,          None),
}

_VALID_PURPOSES = {"HOME", "PERSONAL", "BUSINESS", "VEHICLE", "EDUCATION"}


def input_validation_hook(state: dict[str, Any]) -> dict[str, Any]:
    """Validate the raw `applicant` payload before the graph executes."""
    applicant: dict = state.get("applicant", {})
    errors: list[str] = []

    # Presence
    missing = set(_FIELD_SPEC.keys()) - set(applicant.keys())
    if missing:
        errors.append(f"Missing required fields: {sorted(missing)}")

    # Type + range
    for field, (expected_type, lo, hi) in _FIELD_SPEC.items():
        val = applicant.get(field)
        if val is None:
            continue
        try:
            coerced = expected_type(val)
        except (TypeError, ValueError):
            errors.append(f"'{field}' must be {expected_type.__name__}.")
            continue
        if lo is not None and coerced < lo:
            errors.append(f"'{field}' value {coerced} is below minimum {lo}.")
        if hi is not None and coerced > hi:
            errors.append(f"'{field}' value {coerced} exceeds maximum {hi}.")

    # Domain checks
    purpose = str(applicant.get("loan_purpose", "")).upper()
    if purpose and purpose not in _VALID_PURPOSES:
        errors.append(f"Invalid loan_purpose '{purpose}'. Allowed: {_VALID_PURPOSES}.")

    if errors:
        logger.warning("InputValidationHook: %d error(s): %s", len(errors), errors)
        return {
            **state,
            "workflow_status": "FAILED",
            "errors": state.get("errors", []) + errors,
        }

    logger.debug("InputValidationHook: passed")
    return state
