"""Data Classification — assign and enforce sensitivity tiers on workflow state."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Tier(str, Enum):
    PUBLIC       = "PUBLIC"
    INTERNAL     = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    RESTRICTED   = "RESTRICTED"


# Tier ordering for comparison
_TIER_ORDER = {Tier.PUBLIC: 0, Tier.INTERNAL: 1, Tier.CONFIDENTIAL: 2, Tier.RESTRICTED: 3}


@dataclass
class ClassificationResult:
    tier: Tier
    reasons: list[str] = field(default_factory=list)
    fields_by_tier: dict[str, list[str]] = field(default_factory=dict)


# Field → minimum tier mapping
_FIELD_TIERS: dict[str, Tier] = {
    "pan":              Tier.RESTRICTED,
    "aadhaar":          Tier.RESTRICTED,
    "credit_score":     Tier.RESTRICTED,
    "annual_income":    Tier.RESTRICTED,
    "loan_amount":      Tier.CONFIDENTIAL,
    "property_value":   Tier.CONFIDENTIAL,
    "name":             Tier.CONFIDENTIAL,
    "phone":            Tier.CONFIDENTIAL,
    "email":            Tier.CONFIDENTIAL,
    "dob":              Tier.CONFIDENTIAL,
    "address":          Tier.CONFIDENTIAL,
    "employment_type":  Tier.INTERNAL,
    "state_code":       Tier.INTERNAL,
    "loan_purpose":     Tier.INTERNAL,
    "kyc_verified":     Tier.INTERNAL,
    "decision":         Tier.CONFIDENTIAL,
    "approval_score":   Tier.CONFIDENTIAL,
    "risk_score":       Tier.RESTRICTED,
    "fraud_score":      Tier.RESTRICTED,
    "audit_record_id":  Tier.INTERNAL,
}


class DataClassifier:
    """Derives the aggregate classification tier for a payload."""

    def classify(self, data: dict[str, Any]) -> ClassificationResult:
        fields_by_tier: dict[str, list[str]] = {t.value: [] for t in Tier}
        reasons: list[str] = []
        max_tier = Tier.PUBLIC

        for field_name in data:
            tier = _FIELD_TIERS.get(field_name, Tier.INTERNAL)
            fields_by_tier[tier.value].append(field_name)
            if _TIER_ORDER[tier] > _TIER_ORDER[max_tier]:
                max_tier = tier
                reasons.append(f"Field '{field_name}' requires tier {tier.value}.")

        return ClassificationResult(
            tier=max_tier,
            reasons=reasons,
            fields_by_tier=fields_by_tier,
        )

    @staticmethod
    def enforce(data: dict[str, Any], allowed_tier: Tier) -> dict[str, Any]:
        """Strip fields that exceed the caller's allowed tier."""
        allowed_order = _TIER_ORDER[allowed_tier]
        return {
            k: v for k, v in data.items()
            if _TIER_ORDER.get(_FIELD_TIERS.get(k, Tier.INTERNAL), 0) <= allowed_order
        }
