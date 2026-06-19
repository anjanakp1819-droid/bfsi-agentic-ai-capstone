"""P3TriageAgent — packages borderline cases for human underwriter review."""
from __future__ import annotations

from typing import Any

from .base_agent import AgentResult, AgentStatus, BaseAgent


class TriagePriority:
    P1 = "P1"   # urgent  — fraud suspected / regulatory breach risk
    P2 = "P2"   # high    — risk borderline or compliance warning
    P3 = "P3"   # normal  — soft referral, review within SLA


class P3TriageAgent(BaseAgent):
    """Activated when DecisionAgent or RiskAgent emits ESCALATE.

    Produces a structured triage packet consumed by the human review
    workflow (governance/human_review.py in Phase 7).

    Expected state keys
    -------------------
    validated_applicant, decision, risk_score, fraud_score,
    combined_risk, compliance_warnings, compliance_violations,
    escalate_to_review, hard_reject, reasons
    """

    def __init__(self) -> None:
        super().__init__("P3TriageAgent")

    def _execute(self, state: dict[str, Any]) -> AgentResult:
        app: dict     = state.get("validated_applicant", {})
        risk: float   = float(state.get("risk_score", 0))
        fraud: float  = float(state.get("fraud_score", 0))
        combined: float = float(state.get("combined_risk", 0))
        violations    = state.get("compliance_violations", [])
        warnings      = state.get("compliance_warnings", [])
        reasons       = state.get("reasons", [])

        priority      = self._priority(risk, fraud, violations)
        sla_hours     = self._sla(priority)
        checklist     = self._checklist(state)
        summary       = self._summary(app, risk, fraud, combined, violations, warnings)

        triage_packet = {
            "priority":        priority,
            "sla_hours":       sla_hours,
            "summary":         summary,
            "checklist":       checklist,
            "applicant_ref":   app.get("pan", "UNKNOWN"),
            "loan_amount":     app.get("loan_amount"),
            "loan_purpose":    app.get("loan_purpose"),
            "risk_score":      risk,
            "fraud_score":     fraud,
            "combined_risk":   combined,
            "violations":      violations,
            "warnings":        warnings,
            "escalation_reasons": reasons,
            "requires_human":  True,
            "human_decision":  None,   # filled by reviewer
            "override_by":     None,
        }

        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.ESCALATE,
            output={"triage_packet": triage_packet, "awaiting_human_review": True},
        )

    # ------------------------------------------------------------------

    @staticmethod
    def _priority(risk: float, fraud: float, violations: list) -> str:
        if fraud >= 0.45 or violations:
            return TriagePriority.P1
        if risk >= 0.55 or fraud >= 0.20:
            return TriagePriority.P2
        return TriagePriority.P3

    @staticmethod
    def _sla(priority: str) -> int:
        return {TriagePriority.P1: 4, TriagePriority.P2: 24, TriagePriority.P3: 72}[priority]

    @staticmethod
    def _checklist(state: dict) -> list[str]:
        items: list[str] = ["Verify identity documents (PAN, Aadhaar, photo ID)."]
        if state.get("fraud_score", 0) > 0.20:
            items.append("Run manual AML/CFT check against FIU-IND database.")
        if state.get("compliance_warnings"):
            items.append("Review state-specific enhanced due-diligence requirements.")
        if float(state.get("risk_score", 0)) > 0.50:
            items.append("Obtain last 6 months bank statements and ITR copies.")
        items.append("Document final override decision with justification.")
        return items

    @staticmethod
    def _summary(
        app: dict,
        risk: float,
        fraud: float,
        combined: float,
        violations: list,
        warnings: list,
    ) -> str:
        return (
            f"Applicant {app.get('name', 'N/A')} | "
            f"Loan ₹{app.get('loan_amount', 0):,.0f} ({app.get('loan_purpose', '')}) | "
            f"Risk {risk:.2f} | Fraud {fraud:.2f} | Combined {combined:.2f} | "
            f"Violations {len(violations)} | Warnings {len(warnings)}"
        )
