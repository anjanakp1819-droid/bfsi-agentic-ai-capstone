"""Evaluation dataset — labelled test cases for the loan workflow."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class EvalCase:
    case_id:            str
    description:        str
    applicant:          dict[str, Any]
    expected_decision:  str          # APPROVED | REJECTED | REFERRED
    expected_risk_band: str          # LOW | MEDIUM | HIGH | VERY_HIGH
    tags:               list[str] = field(default_factory=list)


class EvalDataset:
    """Loads or generates labelled evaluation cases."""

    def __init__(self, cases: list[EvalCase] | None = None) -> None:
        self._cases = cases or self._default_cases()

    def __len__(self) -> int:
        return len(self._cases)

    def __iter__(self):
        return iter(self._cases)

    def filter_by_tag(self, tag: str) -> list[EvalCase]:
        return [c for c in self._cases if tag in c.tags]

    def to_dicts(self) -> list[dict]:
        return [
            {
                "case_id":            c.case_id,
                "applicant":          c.applicant,
                "expected_decision":  c.expected_decision,
                "expected_risk_band": c.expected_risk_band,
                "tags":               c.tags,
            }
            for c in self._cases
        ]

    @classmethod
    def from_json(cls, path: str | Path) -> "EvalDataset":
        with open(path) as f:
            raw = json.load(f)
        cases = [
            EvalCase(
                case_id=r["case_id"],
                description=r.get("description", ""),
                applicant=r["applicant"],
                expected_decision=r["expected_decision"],
                expected_risk_band=r.get("expected_risk_band", "MEDIUM"),
                tags=r.get("tags", []),
            )
            for r in raw
        ]
        return cls(cases)

    # ------------------------------------------------------------------
    # Built-in labelled cases (covers happy path + all rejection paths)
    # ------------------------------------------------------------------

    @staticmethod
    def _default_cases() -> list[EvalCase]:
        _BASE = {
            "kyc_verified": True, "has_existing_default": False,
            "employment_type": "SALARIED", "loan_purpose": "HOME",
            "tenure_months": 240, "interest_rate": 8.5,
            "monthly_expenses": 20_000, "missed_payments_12m": 0,
        }

        def app(**kwargs):
            return {**_BASE, **kwargs}

        return [
            EvalCase("TC001", "Prime applicant — clear approve",
                app(name="Prime User",  pan="AAAAA1111A", age=35,
                    annual_income=2_400_000, monthly_income=200_000,
                    loan_amount=5_000_000, property_value=9_000_000,
                    employment_tenure_months=84, state_code="MH",
                    credit_score=820, existing_monthly_obligations=10_000),
                "APPROVED", "LOW", ["happy_path"]),

            EvalCase("TC002", "Low income — affordability fail",
                app(name="Low Income", pan="BBBBB2222B", age=28,
                    annual_income=300_000, monthly_income=25_000,
                    loan_amount=4_000_000, property_value=5_000_000,
                    employment_tenure_months=24, state_code="KA",
                    credit_score=700, existing_monthly_obligations=5_000),
                "REJECTED", "HIGH", ["rejection", "affordability"]),

            EvalCase("TC003", "KYC missing — compliance fail",
                app(name="No KYC",    pan="CCCCC3333C", age=40,
                    annual_income=1_200_000, monthly_income=100_000,
                    loan_amount=3_000_000, property_value=5_000_000,
                    employment_tenure_months=48, state_code="TN",
                    credit_score=750, existing_monthly_obligations=8_000,
                    kyc_verified=False),
                "REJECTED", "MEDIUM", ["rejection", "compliance"]),

            EvalCase("TC004", "Existing default — RBI block",
                app(name="Defaulter", pan="DDDDD4444D", age=45,
                    annual_income=1_800_000, monthly_income=150_000,
                    loan_amount=4_000_000, property_value=6_000_000,
                    employment_tenure_months=60, state_code="GJ",
                    credit_score=600, existing_monthly_obligations=20_000,
                    has_existing_default=True),
                "REJECTED", "VERY_HIGH", ["rejection", "compliance"]),

            EvalCase("TC005", "Borderline risk — refer to underwriter",
                app(name="Borderline", pan="EEEEE5555E", age=32,
                    annual_income=900_000, monthly_income=75_000,
                    loan_amount=3_500_000, property_value=4_500_000,
                    employment_tenure_months=18, state_code="UP",
                    credit_score=695, existing_monthly_obligations=15_000),
                "REFERRED", "HIGH", ["escalation"]),

            EvalCase("TC006", "High LTV — compliance warning",
                app(name="High LTV",  pan="FFFFF6666F", age=38,
                    annual_income=1_500_000, monthly_income=125_000,
                    loan_amount=4_300_000, property_value=4_800_000,
                    employment_tenure_months=72, state_code="DL",
                    credit_score=740, existing_monthly_obligations=12_000),
                "REFERRED", "MEDIUM", ["escalation", "ltv"]),

            EvalCase("TC007", "Fraud signal — document inconsistency",
                app(name="Fraud Flag", pan="GGGGG7777G", age=33,
                    annual_income=1_200_000, monthly_income=100_000,
                    loan_amount=3_000_000, property_value=5_000_000,
                    employment_tenure_months=36, state_code="MH",
                    credit_score=730, existing_monthly_obligations=10_000,
                    income_doc_inconsistency=True, multiple_applications_7d=4),
                "REJECTED", "HIGH", ["fraud"]),

            EvalCase("TC008", "Senior applicant age warning",
                app(name="Senior",    pan="HHHHH8888H", age=67,
                    annual_income=2_000_000, monthly_income=166_667,
                    loan_amount=4_000_000, property_value=8_000_000,
                    employment_tenure_months=120, state_code="MH",
                    credit_score=800, existing_monthly_obligations=5_000),
                "REFERRED", "LOW", ["escalation", "age"]),

            EvalCase("TC009", "Personal loan — approved",
                app(name="Pers User", pan="IIIII9999I", age=30,
                    annual_income=900_000, monthly_income=75_000,
                    loan_amount=500_000, property_value=0,
                    employment_tenure_months=36, state_code="KA",
                    credit_score=760, existing_monthly_obligations=5_000,
                    loan_purpose="PERSONAL"),
                "APPROVED", "LOW", ["happy_path", "personal"]),

            EvalCase("TC010", "Blacklisted applicant — hard reject",
                app(name="Blacklist", pan="JJJJJ0000J", age=42,
                    annual_income=2_000_000, monthly_income=166_667,
                    loan_amount=5_000_000, property_value=8_000_000,
                    employment_tenure_months=60, state_code="MH",
                    credit_score=780, existing_monthly_obligations=10_000,
                    blacklist_hit=True),
                "REJECTED", "VERY_HIGH", ["fraud", "hard_reject"]),
        ]
