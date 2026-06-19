"""Financial assessment skill — affordability, DTI, EMI, and viability scoring."""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class FinancialResult:
    emi: float                      # monthly instalment (₹)
    dti_ratio: float                # debt-to-income (0–1)
    affordability_score: float      # 0 (cannot afford) – 1 (comfortably affordable)
    disposable_income: float        # monthly after EMI + existing debt (₹)
    recommended_loan_amount: float  # adjusted amount if original is too high
    viable: bool
    notes: list[str] = field(default_factory=list)


class FinancialAssessor:
    """Computes EMI, DTI, disposable income, and an affordability score.

    Uses reducing-balance EMI formula standard in BFSI.
    """

    # Internal policy constants
    MAX_DTI: float = 0.50           # 50 % of gross monthly income
    MIN_DISPOSABLE: float = 15_000  # ₹15,000 / month post all obligations
    EMI_INCOME_CAP: float = 0.40    # EMI ≤ 40 % of net monthly income

    def assess(
        self,
        loan_amount: float,
        annual_interest_rate: float,  # e.g. 8.5 for 8.5 %
        tenure_months: int,
        gross_monthly_income: float,
        existing_monthly_obligations: float = 0.0,
        monthly_expenses: float = 0.0,
    ) -> FinancialResult:
        emi = self._calculate_emi(loan_amount, annual_interest_rate, tenure_months)
        total_obligations = existing_monthly_obligations + emi
        dti = total_obligations / gross_monthly_income if gross_monthly_income > 0 else 1.0
        disposable = gross_monthly_income - total_obligations - monthly_expenses

        affordability = self._affordability_score(emi, gross_monthly_income, dti, disposable)
        viable = dti <= self.MAX_DTI and disposable >= self.MIN_DISPOSABLE
        recommended = (
            loan_amount if viable
            else self._max_viable_loan(
                annual_interest_rate, tenure_months,
                gross_monthly_income, existing_monthly_obligations, monthly_expenses
            )
        )
        notes = self._notes(dti, disposable, emi, gross_monthly_income, viable)
        logger.debug("FinancialAssessor emi=%.2f dti=%.3f viable=%s", emi, dti, viable)
        return FinancialResult(
            emi=round(emi, 2),
            dti_ratio=round(dti, 4),
            affordability_score=round(affordability, 4),
            disposable_income=round(disposable, 2),
            recommended_loan_amount=round(recommended, 2),
            viable=viable,
            notes=notes,
        )

    # ------------------------------------------------------------------

    @staticmethod
    def _calculate_emi(principal: float, annual_rate: float, months: int) -> float:
        if annual_rate == 0:
            return principal / months
        r = annual_rate / (12 * 100)
        return principal * r * math.pow(1 + r, months) / (math.pow(1 + r, months) - 1)

    def _affordability_score(
        self,
        emi: float,
        income: float,
        dti: float,
        disposable: float,
    ) -> float:
        if income <= 0:
            return 0.0
        emi_ratio_score = max(0.0, 1.0 - emi / (income * self.EMI_INCOME_CAP))
        dti_score = max(0.0, 1.0 - dti / self.MAX_DTI)
        disposable_score = min(1.0, disposable / (self.MIN_DISPOSABLE * 3))
        return (emi_ratio_score * 0.4 + dti_score * 0.4 + disposable_score * 0.2)

    def _max_viable_loan(
        self,
        annual_rate: float,
        months: int,
        income: float,
        existing_obligations: float,
        expenses: float,
    ) -> float:
        max_emi = (income * self.EMI_INCOME_CAP) - existing_obligations
        max_emi = max(0.0, max_emi)
        if annual_rate == 0 or max_emi <= 0:
            return max_emi * months
        r = annual_rate / (12 * 100)
        factor = (math.pow(1 + r, months) - 1) / (r * math.pow(1 + r, months))
        return max_emi * factor

    def _notes(
        self,
        dti: float,
        disposable: float,
        emi: float,
        income: float,
        viable: bool,
    ) -> list[str]:
        notes: list[str] = []
        if dti > self.MAX_DTI:
            notes.append(f"DTI {dti:.1%} exceeds 50% policy maximum.")
        if disposable < self.MIN_DISPOSABLE:
            notes.append(f"Disposable income ₹{disposable:,.0f} below ₹15,000 floor.")
        if income > 0 and emi / income > self.EMI_INCOME_CAP:
            notes.append(f"EMI consumes {emi/income:.1%} of income, above 40% cap.")
        if viable:
            notes.append("Applicant meets all affordability criteria.")
        return notes
