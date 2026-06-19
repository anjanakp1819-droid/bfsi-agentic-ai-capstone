"""ComplianceAgent — runs ComplianceValidator and maps result into workflow state."""
from __future__ import annotations

from typing import Any

from skills.compliance_validation import ComplianceValidator, ComplianceStatus
from skills.financial_assessment import FinancialAssessor

from .base_agent import AgentResult, AgentStatus, BaseAgent


class ComplianceAgent(BaseAgent):
    """Validates RBI / internal policy compliance and runs affordability check.

    Expected state keys
    -------------------
    validated_applicant : dict  (from CustomerAgent)
    knowledge_context   : dict  (from KnowledgeAgent)
    """

    def __init__(
        self,
        validator: ComplianceValidator | None = None,
        assessor: FinancialAssessor | None = None,
    ) -> None:
        super().__init__("ComplianceAgent")
        self._validator = validator or ComplianceValidator()
        self._assessor  = assessor  or FinancialAssessor()

    def _execute(self, state: dict[str, Any]) -> AgentResult:
        app: dict = state.get("validated_applicant", {})
        policy: dict = state.get("knowledge_context", {}).get("loan_policy", {})

        # ── Compliance rule-chain ──────────────────────────────────────
        comp = self._validator.validate(
            age=int(app.get("age", 0)),
            kyc_verified=bool(app.get("kyc_verified", False)),
            annual_income=float(app.get("annual_income", 0)),
            loan_amount=float(app.get("loan_amount", 0)),
            property_value=float(app.get("property_value", 1)),
            has_existing_default=bool(app.get("has_existing_default", False)),
            state_code=str(app.get("state_code", "")),
            loan_purpose=str(app.get("loan_purpose", "HOME")),
        )

        # ── Financial affordability ────────────────────────────────────
        tenure = int(app.get("tenure_months", 240))
        tenure = max(
            policy.get("min_tenure_months", 12),
            min(tenure, policy.get("max_tenure_months", 360)),
        )
        fin = self._assessor.assess(
            loan_amount=float(app.get("loan_amount", 0)),
            annual_interest_rate=float(app.get("interest_rate", 8.5)),
            tenure_months=tenure,
            gross_monthly_income=float(app.get("monthly_income", 0)),
            existing_monthly_obligations=float(app.get("existing_monthly_obligations", 0)),
            monthly_expenses=float(app.get("monthly_expenses", 0)),
        )

        hard_fail = comp.status == ComplianceStatus.FAIL or not fin.viable
        status = AgentStatus.FAILED if hard_fail else AgentStatus.SUCCESS

        errors: list[str] = []
        if comp.violations:
            errors.extend(comp.violations)
        if not fin.viable:
            errors.extend(fin.notes)

        return AgentResult(
            agent_name=self.name,
            status=status,
            output={
                "compliance_status":    comp.status,
                "compliance_score":     comp.compliance_score,
                "compliance_violations": comp.violations,
                "compliance_warnings":  comp.warnings,
                "compliance_rules":     [
                    {"id": r.rule_id, "status": r.status, "msg": r.message}
                    for r in comp.rules
                ],
                "emi":                  fin.emi,
                "dti_ratio":            fin.dti_ratio,
                "affordability_score":  fin.affordability_score,
                "disposable_income":    fin.disposable_income,
                "recommended_loan":     fin.recommended_loan_amount,
                "financially_viable":   fin.viable,
                "tenure_months":        tenure,
            },
            errors=errors,
        )
