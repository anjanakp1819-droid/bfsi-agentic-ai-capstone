"""Credit risk scoring skill — deterministic rule engine + weighted scorecard."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class RiskBand(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    VERY_HIGH = "VERY_HIGH"


@dataclass
class RiskResult:
    score: float                   # 0.0 (best) – 1.0 (worst)
    band: RiskBand
    reasons: list[str] = field(default_factory=list)
    confidence: float = 1.0
    raw_factors: dict = field(default_factory=dict)


class RiskAnalyzer:
    """Weighted scorecard credit-risk analyser.

    Weights are configurable at construction; defaults reflect typical
    BFSI underwriting heuristics.
    """

    _DEFAULT_WEIGHTS: dict[str, float] = {
        "credit_score":      0.35,
        "debt_to_income":    0.25,
        "employment_tenure": 0.15,
        "loan_to_value":     0.15,
        "payment_history":   0.10,
    }

    def __init__(self, weights: dict[str, float] | None = None) -> None:
        self.weights = weights or self._DEFAULT_WEIGHTS
        if abs(sum(self.weights.values()) - 1.0) > 1e-6:
            raise ValueError("Weights must sum to 1.0")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def analyze(
        self,
        credit_score: int,
        monthly_income: float,
        monthly_debt: float,
        employment_tenure_months: int,
        loan_amount: float,
        property_value: float,
        missed_payments_12m: int = 0,
    ) -> RiskResult:
        factors = self._compute_factors(
            credit_score,
            monthly_income,
            monthly_debt,
            employment_tenure_months,
            loan_amount,
            property_value,
            missed_payments_12m,
        )
        score = sum(self.weights[k] * factors[k] for k in self.weights)
        score = round(min(max(score, 0.0), 1.0), 4)
        band = self._band(score)
        reasons = self._reasons(factors, credit_score, monthly_income, monthly_debt)
        logger.debug("RiskAnalyzer score=%.4f band=%s", score, band)
        return RiskResult(
            score=score,
            band=band,
            reasons=reasons,
            confidence=0.92,
            raw_factors=factors,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_factors(
        credit_score: int,
        monthly_income: float,
        monthly_debt: float,
        employment_tenure_months: int,
        loan_amount: float,
        property_value: float,
        missed_payments_12m: int,
    ) -> dict[str, float]:
        # Each factor normalised to 0 (good) → 1 (risky)
        cs_risk = max(0.0, (750 - min(credit_score, 900)) / 650)

        dti = (monthly_debt / monthly_income) if monthly_income > 0 else 1.0
        dti_risk = min(dti / 0.6, 1.0)

        tenure_risk = max(0.0, 1.0 - employment_tenure_months / 60)

        ltv = (loan_amount / property_value) if property_value > 0 else 1.0
        ltv_risk = min(max((ltv - 0.5) / 0.5, 0.0), 1.0)

        payment_risk = min(missed_payments_12m / 3, 1.0)

        return {
            "credit_score":      round(cs_risk, 4),
            "debt_to_income":    round(dti_risk, 4),
            "employment_tenure": round(tenure_risk, 4),
            "loan_to_value":     round(ltv_risk, 4),
            "payment_history":   round(payment_risk, 4),
        }

    @staticmethod
    def _band(score: float) -> RiskBand:
        if score < 0.25:
            return RiskBand.LOW
        if score < 0.50:
            return RiskBand.MEDIUM
        if score < 0.75:
            return RiskBand.HIGH
        return RiskBand.VERY_HIGH

    @staticmethod
    def _reasons(
        factors: dict[str, float],
        credit_score: int,
        monthly_income: float,
        monthly_debt: float,
    ) -> list[str]:
        reasons: list[str] = []
        if factors["credit_score"] > 0.5:
            reasons.append(f"Credit score {credit_score} is below acceptable threshold (750).")
        if factors["debt_to_income"] > 0.5:
            dti = round(monthly_debt / monthly_income * 100, 1) if monthly_income else 0
            reasons.append(f"Debt-to-income ratio {dti}% exceeds 30% guideline.")
        if factors["employment_tenure"] > 0.5:
            reasons.append("Employment tenure is less than 30 months.")
        if factors["loan_to_value"] > 0.5:
            reasons.append("Loan-to-value ratio exceeds 75%, increasing collateral risk.")
        if factors["payment_history"] > 0.3:
            reasons.append("Missed payments detected in last 12 months.")
        if not reasons:
            reasons.append("All risk indicators within acceptable range.")
        return reasons
