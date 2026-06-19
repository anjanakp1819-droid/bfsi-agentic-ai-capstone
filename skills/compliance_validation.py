"""Compliance validation skill — RBI guideline & internal policy rule engine."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

logger = logging.getLogger(__name__)


class ComplianceStatus(str, Enum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"


@dataclass
class RuleResult:
    rule_id: str
    status: ComplianceStatus
    message: str


@dataclass
class ComplianceResult:
    status: ComplianceStatus          # aggregate
    rules: list[RuleResult] = field(default_factory=list)
    violations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    compliance_score: float = 1.0    # 0–1; 1 = fully compliant


Rule = Callable[..., RuleResult]


class ComplianceValidator:
    """Runs a configurable rule chain against loan application attributes.

    Rules are evaluated in registration order; first FAIL short-circuits
    only if `fail_fast=True`.
    """

    def __init__(self, fail_fast: bool = False) -> None:
        self.fail_fast = fail_fast
        self._rules: list[Rule] = [
            self._rule_minimum_age,
            self._rule_kyc_complete,
            self._rule_income_threshold,
            self._rule_max_loan_amount,
            self._rule_ltv_cap,
            self._rule_existing_defaults,
            self._rule_geography,
        ]

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def validate(
        self,
        age: int,
        kyc_verified: bool,
        annual_income: float,
        loan_amount: float,
        property_value: float,
        has_existing_default: bool,
        state_code: str,
        loan_purpose: str = "HOME",
    ) -> ComplianceResult:
        ctx = {
            "age": age,
            "kyc_verified": kyc_verified,
            "annual_income": annual_income,
            "loan_amount": loan_amount,
            "property_value": property_value,
            "has_existing_default": has_existing_default,
            "state_code": state_code,
            "loan_purpose": loan_purpose,
        }
        results: list[RuleResult] = []
        for rule in self._rules:
            r = rule(**ctx)
            results.append(r)
            if self.fail_fast and r.status == ComplianceStatus.FAIL:
                break

        violations = [r.message for r in results if r.status == ComplianceStatus.FAIL]
        warnings   = [r.message for r in results if r.status == ComplianceStatus.WARN]

        if violations:
            agg = ComplianceStatus.FAIL
        elif warnings:
            agg = ComplianceStatus.WARN
        else:
            agg = ComplianceStatus.PASS

        score = round(1.0 - len(violations) * 0.2 - len(warnings) * 0.05, 2)
        score = max(0.0, score)

        logger.debug("ComplianceValidator status=%s violations=%d", agg, len(violations))
        return ComplianceResult(
            status=agg,
            rules=results,
            violations=violations,
            warnings=warnings,
            compliance_score=score,
        )

    # ------------------------------------------------------------------
    # Rules (RBI / internal policy)
    # ------------------------------------------------------------------

    @staticmethod
    def _rule_minimum_age(age: int, **_) -> RuleResult:
        if age < 21:
            return RuleResult("AGE_001", ComplianceStatus.FAIL,
                              f"Applicant age {age} is below RBI minimum of 21.")
        if age > 65:
            return RuleResult("AGE_001", ComplianceStatus.WARN,
                              f"Applicant age {age} exceeds standard retirement threshold.")
        return RuleResult("AGE_001", ComplianceStatus.PASS, "Age within permitted range.")

    @staticmethod
    def _rule_kyc_complete(kyc_verified: bool, **_) -> RuleResult:
        if not kyc_verified:
            return RuleResult("KYC_001", ComplianceStatus.FAIL,
                              "KYC verification incomplete — mandatory under PMLA.")
        return RuleResult("KYC_001", ComplianceStatus.PASS, "KYC verified.")

    @staticmethod
    def _rule_income_threshold(annual_income: float, loan_amount: float, **_) -> RuleResult:
        if annual_income <= 0:
            return RuleResult("INC_001", ComplianceStatus.FAIL, "Annual income must be positive.")
        foir = loan_amount / annual_income
        if foir > 5.0:
            return RuleResult("INC_001", ComplianceStatus.FAIL,
                              f"FOIR {foir:.2f}x exceeds 5x annual income cap.")
        if foir > 4.0:
            return RuleResult("INC_001", ComplianceStatus.WARN,
                              f"FOIR {foir:.2f}x approaching limit; enhanced scrutiny required.")
        return RuleResult("INC_001", ComplianceStatus.PASS, "Income-to-loan ratio acceptable.")

    @staticmethod
    def _rule_max_loan_amount(loan_amount: float, **_) -> RuleResult:
        MAX_CRORE = 10_00_00_000  # ₹10 Cr
        if loan_amount > MAX_CRORE:
            return RuleResult("LMT_001", ComplianceStatus.FAIL,
                              "Loan amount exceeds ₹10 Cr retail lending cap.")
        return RuleResult("LMT_001", ComplianceStatus.PASS, "Loan amount within policy limit.")

    @staticmethod
    def _rule_ltv_cap(loan_amount: float, property_value: float, **_) -> RuleResult:
        if property_value <= 0:
            return RuleResult("LTV_001", ComplianceStatus.FAIL, "Property value must be positive.")
        ltv = loan_amount / property_value
        if ltv > 0.90:
            return RuleResult("LTV_001", ComplianceStatus.FAIL,
                              f"LTV {ltv:.0%} exceeds RBI cap of 90%.")
        if ltv > 0.80:
            return RuleResult("LTV_001", ComplianceStatus.WARN,
                              f"LTV {ltv:.0%} between 80–90%; additional provisioning required.")
        return RuleResult("LTV_001", ComplianceStatus.PASS, f"LTV {ltv:.0%} within safe range.")

    @staticmethod
    def _rule_existing_defaults(has_existing_default: bool, **_) -> RuleResult:
        if has_existing_default:
            return RuleResult("DEF_001", ComplianceStatus.FAIL,
                              "Applicant has an existing default — ineligible per RBI NPA norms.")
        return RuleResult("DEF_001", ComplianceStatus.PASS, "No existing defaults on record.")

    @staticmethod
    def _rule_geography(state_code: str, **_) -> RuleResult:
        RESTRICTED = {"JK", "MN", "AR"}  # example restricted zones
        if state_code.upper() in RESTRICTED:
            return RuleResult("GEO_001", ComplianceStatus.WARN,
                              f"State {state_code} flagged for enhanced due-diligence.")
        return RuleResult("GEO_001", ComplianceStatus.PASS, "Geography within standard zone.")
