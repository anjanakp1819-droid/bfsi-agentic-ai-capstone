"""DecisionAgent — final loan approval / rejection with explainable reasoning."""
from __future__ import annotations

from typing import Any

from .base_agent import AgentResult, AgentStatus, BaseAgent


class DecisionOutcome:
    APPROVED  = "APPROVED"
    REJECTED  = "REJECTED"
    REFERRED  = "REFERRED"   # manual underwriter review required


class DecisionAgent(BaseAgent):
    """Synthesises all upstream signals into a final, explainable decision.

    Decision matrix
    ---------------
    hard_reject = True                    → REJECTED  (no override)
    compliance FAIL or not financially viable → REJECTED
    escalate_to_review = True             → REFERRED
    all checks pass                       → APPROVED  (subject to conditions)

    Expected state keys
    -------------------
    validated_applicant   : dict
    risk_score            : float
    fraud_score           : float
    combined_risk         : float
    hard_reject           : bool
    escalate_to_review    : bool
    compliance_status     : str
    financially_viable    : bool
    affordability_score   : float
    compliance_score      : float
    knowledge_context     : dict
    """

    # Weights for the final approval score (must sum to 1.0)
    _WEIGHTS = {
        "creditworthiness":  0.35,
        "compliance":        0.25,
        "affordability":     0.25,
        "fraud_clean":       0.15,
    }

    def __init__(self, min_approval_score: float = 0.55) -> None:
        super().__init__("DecisionAgent")
        self.min_approval_score = min_approval_score

    def _execute(self, state: dict[str, Any]) -> AgentResult:
        hard_reject      = bool(state.get("hard_reject", False))
        escalate         = bool(state.get("escalate_to_review", False))
        comp_status      = str(state.get("compliance_status", "FAIL"))
        fin_viable       = bool(state.get("financially_viable", False))
        risk_score       = float(state.get("risk_score", 1.0))
        fraud_score      = float(state.get("fraud_score", 1.0))
        afford_score     = float(state.get("affordability_score", 0.0))
        comp_score       = float(state.get("compliance_score", 0.0))

        # ── Hard gates ─────────────────────────────────────────────────
        if hard_reject:
            return self._build(
                DecisionOutcome.REJECTED,
                0.0, state,
                ["Application rejected: risk or fraud threshold breached."],
            )

        if comp_status == "FAIL" or not fin_viable:
            return self._build(
                DecisionOutcome.REJECTED,
                0.0, state,
                ["Application rejected: compliance violation or unaffordable loan."],
            )

        # ── Soft gate — referral ───────────────────────────────────────
        if escalate:
            return self._build(
                DecisionOutcome.REFERRED,
                None, state,
                ["Application referred to human underwriter for manual review."],
            )

        # ── Scoring for borderline accept / refer ──────────────────────
        approval_score = self._score(risk_score, comp_score, afford_score, fraud_score)

        if approval_score < self.min_approval_score:
            return self._build(
                DecisionOutcome.REFERRED,
                approval_score, state,
                [f"Approval score {approval_score:.2f} below threshold; manual review required."],
            )

        conditions = self._conditions(state)
        return self._build(
            DecisionOutcome.APPROVED,
            approval_score, state,
            [f"Loan approved with {len(conditions)} condition(s)."],
            conditions=conditions,
        )

    # ------------------------------------------------------------------

    def _score(
        self,
        risk: float,
        compliance: float,
        affordability: float,
        fraud: float,
    ) -> float:
        w = self._WEIGHTS
        raw = (
            w["creditworthiness"] * (1.0 - risk)
            + w["compliance"]     * compliance
            + w["affordability"]  * affordability
            + w["fraud_clean"]    * (1.0 - fraud)
        )
        return round(min(max(raw, 0.0), 1.0), 4)

    @staticmethod
    def _conditions(state: dict) -> list[str]:
        conds: list[str] = []
        app = state.get("validated_applicant", {})
        if state.get("compliance_warnings"):
            conds.append("Enhanced due-diligence documentation required.")
        if float(state.get("dti_ratio", 0)) > 0.40:
            conds.append("Debt-to-income > 40%: additional income proof required.")
        if app.get("loan_purpose") == "HOME":
            conds.append("Property valuation report from empanelled valuer mandatory.")
        if float(state.get("risk_score", 0)) > 0.40:
            conds.append("Life insurance cover equal to loan amount required.")
        return conds

    def _build(
        self,
        outcome: str,
        approval_score: float | None,
        state: dict,
        reasons: list[str],
        conditions: list[str] | None = None,
    ) -> AgentResult:
        app = state.get("validated_applicant", {})
        status = (
            AgentStatus.SUCCESS  if outcome == DecisionOutcome.APPROVED  else
            AgentStatus.ESCALATE if outcome == DecisionOutcome.REFERRED   else
            AgentStatus.FAILED
        )
        output = {
            "decision":       outcome,
            "approval_score": approval_score,
            "reasons":        reasons,
            "conditions":     conditions or [],
            "loan_amount":    app.get("loan_amount"),
            "recommended_loan": state.get("recommended_loan"),
            "emi":            state.get("emi"),
            "tenure_months":  state.get("tenure_months"),
        }
        return AgentResult(
            agent_name=self.name,
            status=status,
            output=output,
            errors=reasons if outcome == DecisionOutcome.REJECTED else [],
        )
