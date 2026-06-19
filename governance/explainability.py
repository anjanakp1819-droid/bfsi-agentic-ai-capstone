"""Explainability — human-readable reasoning chain from workflow state."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class FactorContribution:
    factor: str
    value: Any
    weight: float
    impact: str        # POSITIVE | NEGATIVE | NEUTRAL
    description: str


@dataclass
class ExplanationReport:
    decision: str
    approval_score: float | None
    summary: str
    key_factors: list[FactorContribution]
    policy_references: list[str]
    conditions: list[str]
    plain_english: str


class Explainer:
    """Generates a structured explanation report from final workflow state.

    Intended for:
      - Applicant-facing rejection letters (plain_english)
      - Auditor review (key_factors + policy_references)
      - Regulator disclosure (full ExplanationReport)
    """

    def explain(self, state: dict[str, Any]) -> ExplanationReport:
        decision        = state.get("decision", "UNKNOWN")
        approval_score  = state.get("approval_score")
        risk_score      = float(state.get("risk_score", 0))
        fraud_score     = float(state.get("fraud_score", 0))
        compliance_score = float(state.get("compliance_score", 1))
        afford_score    = float(state.get("affordability_score", 0))
        app             = state.get("validated_applicant", {})

        factors = self._build_factors(
            risk_score, fraud_score, compliance_score, afford_score,
            state.get("dti_ratio", 0), app
        )
        policy_refs = self._policy_refs(state)
        summary     = self._summary(decision, approval_score, factors)
        plain       = self._plain_english(decision, factors, state)

        return ExplanationReport(
            decision=decision,
            approval_score=approval_score,
            summary=summary,
            key_factors=factors,
            policy_references=policy_refs,
            conditions=state.get("conditions", []),
            plain_english=plain,
        )

    # ------------------------------------------------------------------

    @staticmethod
    def _build_factors(
        risk: float, fraud: float, compliance: float,
        afford: float, dti: float, app: dict,
    ) -> list[FactorContribution]:
        factors = []

        cs = int(app.get("credit_score", 0))
        impact = "POSITIVE" if cs >= 750 else ("NEGATIVE" if cs < 650 else "NEUTRAL")
        factors.append(FactorContribution(
            "Credit Score", cs, 0.35, impact,
            f"Score {cs} {'meets' if cs >= 750 else 'does not meet'} the 750 benchmark.",
        ))

        impact = "NEGATIVE" if risk > 0.5 else ("POSITIVE" if risk < 0.25 else "NEUTRAL")
        factors.append(FactorContribution(
            "Credit Risk", round(risk, 3), 0.35, impact,
            f"Composite credit risk score {risk:.2f} ({'HIGH' if risk > 0.5 else 'ACCEPTABLE'}).",
        ))

        impact = "POSITIVE" if compliance >= 0.9 else ("NEGATIVE" if compliance < 0.6 else "NEUTRAL")
        factors.append(FactorContribution(
            "Compliance", round(compliance, 3), 0.25, impact,
            f"Policy compliance score {compliance:.2f}.",
        ))

        impact = "POSITIVE" if afford >= 0.7 else ("NEGATIVE" if afford < 0.4 else "NEUTRAL")
        factors.append(FactorContribution(
            "Affordability", round(afford, 3), 0.25, impact,
            f"Affordability score {afford:.2f}; DTI ratio {dti:.1%}.",
        ))

        impact = "NEGATIVE" if fraud > 0.2 else "POSITIVE"
        factors.append(FactorContribution(
            "Fraud Risk", round(fraud, 3), 0.15, impact,
            f"Fraud signal score {fraud:.2f} ({'ELEVATED' if fraud > 0.2 else 'CLEAN'}).",
        ))

        return sorted(factors, key=lambda f: abs(f.weight), reverse=True)

    @staticmethod
    def _policy_refs(state: dict) -> list[str]:
        refs = ["RBI Master Circular on Housing Finance (2024)"]
        purpose = state.get("validated_applicant", {}).get("loan_purpose", "HOME")
        if purpose == "HOME":
            refs.append("RBI Circular RBI/2023-24/73 — LTV norms for housing loans.")
        if state.get("compliance_violations"):
            refs.append("Internal Credit Policy v3.2 — Section 4: Eligibility Criteria.")
        if state.get("fraud_score", 0) > 0.2:
            refs.append("PMLA 2002 / RBI KYC Master Direction 2016.")
        return refs

    @staticmethod
    def _summary(decision: str, score: float | None, factors: list[FactorContribution]) -> str:
        neg = [f.factor for f in factors if f.impact == "NEGATIVE"]
        pos = [f.factor for f in factors if f.impact == "POSITIVE"]
        score_str = f" (score: {score:.2f})" if score is not None else ""
        return (
            f"Decision: {decision}{score_str}. "
            f"Positive factors: {', '.join(pos) or 'none'}. "
            f"Adverse factors: {', '.join(neg) or 'none'}."
        )

    @staticmethod
    def _plain_english(decision: str, factors: list[FactorContribution], state: dict) -> str:
        adverse = [f for f in factors if f.impact == "NEGATIVE"]
        if decision == "APPROVED":
            conds = state.get("conditions", [])
            cond_text = (" Subject to: " + "; ".join(conds)) if conds else ""
            return f"Your loan application has been approved.{cond_text}"
        if decision == "REFERRED":
            return (
                "Your application requires additional review by our underwriting team. "
                "You will be contacted within the applicable SLA period."
            )
        reasons = "; ".join(f.description for f in adverse) if adverse else "policy criteria not met"
        return (
            f"We are unable to approve your loan application at this time. "
            f"Reason(s): {reasons}. "
            f"You may reapply after addressing the above factors."
        )
