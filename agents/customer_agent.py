"""CustomerAgent — normalises and validates raw applicant input."""
from __future__ import annotations

import re
from typing import Any

from .base_agent import AgentResult, AgentStatus, BaseAgent

_PAN_RE  = re.compile(r"^[A-Z]{5}\d{4}[A-Z]$")
_AADHAAR_RE = re.compile(r"^\d{12}$")
_PHONE_RE   = re.compile(r"^[6-9]\d{9}$")


class CustomerAgent(BaseAgent):
    """Validates applicant profile, normalises field types, detects missing data.

    Expected state keys
    -------------------
    applicant: dict with sub-keys:
        name, pan, aadhaar, phone, age, annual_income, loan_amount,
        loan_purpose, property_value, employment_type, employment_tenure_months,
        state_code, kyc_verified, existing_monthly_obligations,
        monthly_expenses, missed_payments_12m
    """

    _REQUIRED = {
        "name", "pan", "age", "annual_income", "loan_amount",
        "loan_purpose", "property_value", "employment_type",
        "employment_tenure_months", "state_code", "kyc_verified",
    }

    _NUMERIC_DEFAULTS = {
        "existing_monthly_obligations": 0.0,
        "monthly_expenses": 0.0,
        "missed_payments_12m": 0,
    }

    def __init__(self) -> None:
        super().__init__("CustomerAgent")

    def _execute(self, state: dict[str, Any]) -> AgentResult:
        raw: dict = state.get("applicant", {})
        errors: list[str] = []

        # Presence check
        missing = self._REQUIRED - raw.keys()
        if missing:
            errors.append(f"Missing required fields: {sorted(missing)}")

        # Type coercion + validation
        normalised = self._normalise(raw, errors)

        # Identity document validation
        self._validate_identity(normalised, errors)

        if errors:
            return AgentResult(
                agent_name=self.name,
                status=AgentStatus.FAILED,
                errors=errors,
            )

        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.SUCCESS,
            output={"validated_applicant": normalised, "customer_profile_ready": True},
        )

    # ------------------------------------------------------------------

    def _normalise(self, raw: dict, errors: list[str]) -> dict:
        out = dict(raw)

        # Numeric coercions
        for key in ("age", "employment_tenure_months", "missed_payments_12m"):
            if key in out:
                try:
                    out[key] = int(out[key])
                except (TypeError, ValueError):
                    errors.append(f"Field '{key}' must be an integer.")

        for key in ("annual_income", "loan_amount", "property_value",
                    "existing_monthly_obligations", "monthly_expenses"):
            if key in out:
                try:
                    out[key] = float(out[key])
                except (TypeError, ValueError):
                    errors.append(f"Field '{key}' must be a number.")

        # Boolean coercion
        if "kyc_verified" in out and not isinstance(out["kyc_verified"], bool):
            out["kyc_verified"] = str(out["kyc_verified"]).lower() in {"true", "1", "yes"}

        # Apply defaults for optional numerics
        for key, default in self._NUMERIC_DEFAULTS.items():
            out.setdefault(key, default)

        # Derive monthly income for downstream skills
        if "annual_income" in out:
            out["monthly_income"] = round(out["annual_income"] / 12, 2)

        # Normalise strings
        out["pan"]        = str(out.get("pan", "")).strip().upper()
        out["state_code"] = str(out.get("state_code", "")).strip().upper()
        out["name"]       = str(out.get("name", "")).strip().title()

        # Domain validation
        if out.get("age", 0) < 18:
            errors.append("Applicant must be at least 18 years old.")
        if out.get("loan_amount", 0) <= 0:
            errors.append("Loan amount must be positive.")
        if out.get("annual_income", 0) <= 0:
            errors.append("Annual income must be positive.")

        return out

    @staticmethod
    def _validate_identity(data: dict, errors: list[str]) -> None:
        pan = data.get("pan", "")
        if pan and not _PAN_RE.match(pan):
            errors.append(f"PAN '{pan}' format invalid (expected AAAAA0000A).")

        aadhaar = str(data.get("aadhaar", "")).replace(" ", "")
        if aadhaar and not _AADHAAR_RE.match(aadhaar):
            errors.append("Aadhaar must be exactly 12 digits.")

        phone = str(data.get("phone", "")).replace(" ", "")
        if phone and not _PHONE_RE.match(phone):
            errors.append("Phone must be a valid 10-digit Indian mobile number.")
