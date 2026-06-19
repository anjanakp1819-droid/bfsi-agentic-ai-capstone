"""Governance Hook — data classification, PII tagging, access control check."""
from __future__ import annotations

import logging
import os
import re
from typing import Any

logger = logging.getLogger(__name__)

# PII field registry with sensitivity tier
_PII_FIELDS: dict[str, str] = {
    "name":     "CONFIDENTIAL",
    "pan":      "RESTRICTED",
    "aadhaar":  "RESTRICTED",
    "phone":    "CONFIDENTIAL",
    "email":    "CONFIDENTIAL",
    "dob":      "CONFIDENTIAL",
    "address":  "CONFIDENTIAL",
}

# Roles permitted to initiate a workflow
_ALLOWED_ROLES = {"analyst", "underwriter", "admin", "system"}

_AADHAAR_RE = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")
_PHONE_RE   = re.compile(r"\b[6-9]\d{9}\b")


def governance_hook(state: dict[str, Any]) -> dict[str, Any]:
    """Tag PII fields, classify data sensitivity, enforce RBAC."""
    applicant: dict = state.get("applicant", {})
    errors: list[str] = []

    # ── Access control ────────────────────────────────────────────────
    requester_role = str(state.get("requester_role", os.getenv("REQUESTER_ROLE", "system"))).lower()
    if requester_role not in _ALLOWED_ROLES:
        errors.append(f"Role '{requester_role}' is not authorised to initiate underwriting.")
        return {
            **state,
            "workflow_status": "FAILED",
            "errors": state.get("errors", []) + errors,
        }

    # ── PII classification tags ───────────────────────────────────────
    pii_tags: dict[str, str] = {}
    for field, tier in _PII_FIELDS.items():
        if field in applicant:
            pii_tags[field] = tier

    # ── Leakage scan in free-text fields ─────────────────────────────
    warnings: list[str] = []
    for field, value in applicant.items():
        if field in _PII_FIELDS or not isinstance(value, str):
            continue
        if _AADHAAR_RE.search(value):
            warnings.append(f"Possible Aadhaar number detected in field '{field}'.")
        if _PHONE_RE.search(value):
            warnings.append(f"Possible phone number detected in field '{field}'.")

    # ── Overall classification ────────────────────────────────────────
    classification = (
        "RESTRICTED" if "RESTRICTED" in pii_tags.values()
        else "CONFIDENTIAL" if pii_tags
        else "INTERNAL"
    )

    governance_meta = {
        "pii_tags":            pii_tags,
        "data_classification": classification,
        "requester_role":      requester_role,
        "governance_warnings": warnings,
    }

    logger.debug(
        "GovernanceHook: classification=%s pii_fields=%d warnings=%d",
        classification, len(pii_tags), len(warnings),
    )
    return {**state, "governance_meta": governance_meta}
