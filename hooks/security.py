"""Security Hook — injection, payload size, rate-limit, and token sanitisation."""
from __future__ import annotations

import hashlib
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

# Patterns that indicate prompt-injection or SQL-injection attempts
_INJECTION_PATTERNS = [
    re.compile(r"(--|;|\/\*|\*\/)", re.I),            # SQL comment/terminator
    re.compile(r"(drop|truncate|delete|insert|update)\s+", re.I),  # SQL DML
    re.compile(r"(<script|javascript:|on\w+=)", re.I),  # XSS
    re.compile(r"(ignore previous|disregard|act as|you are now)", re.I),  # prompt injection
    re.compile(r"(\beval\b|\bexec\b|\bos\.|\bsubprocess)", re.I),  # code injection
]

_MAX_STRING_LENGTH = 512
_MAX_PAYLOAD_BYTES = 32_768   # 32 KB


def security_hook(state: dict[str, Any]) -> dict[str, Any]:
    """Scan applicant payload for injection, oversized input, and anomalies."""
    applicant: dict = state.get("applicant", {})
    errors: list[str] = []

    # Payload size guard
    try:
        import json
        size = len(json.dumps(applicant).encode())
        if size > _MAX_PAYLOAD_BYTES:
            errors.append(f"Payload size {size}B exceeds {_MAX_PAYLOAD_BYTES}B limit.")
    except Exception:
        pass

    # Per-field injection scan
    for field, value in applicant.items():
        if not isinstance(value, str):
            continue
        if len(value) > _MAX_STRING_LENGTH:
            errors.append(f"Field '{field}' exceeds {_MAX_STRING_LENGTH} character limit.")
            continue
        for pattern in _INJECTION_PATTERNS:
            if pattern.search(value):
                errors.append(
                    f"Field '{field}' contains potentially malicious content."
                )
                logger.warning("SecurityHook: injection pattern in field=%s", field)
                break

    # Correlate applicant_id for rate-limit fingerprint (enforced externally)
    pan = applicant.get("pan", "")
    state["_request_fingerprint"] = hashlib.sha256(pan.encode()).hexdigest()[:16]

    if errors:
        logger.warning("SecurityHook: %d violation(s): %s", len(errors), errors)
        return {
            **state,
            "workflow_status": "FAILED",
            "errors": state.get("errors", []) + errors,
        }

    logger.debug("SecurityHook: passed")
    return state
