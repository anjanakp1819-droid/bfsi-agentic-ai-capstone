"""RiskAgent — orchestrates RiskAnalyzer + FraudDetector, enriches state."""
from __future__ import annotations

from typing import Any

from skills.risk_analysis import RiskAnalyzer, RiskBand
from skills.fraud_detection import FraudDetector, FraudRisk

from .base_agent import AgentResult, AgentStatus, BaseAgent


class RiskAgent(BaseAgent):
    """Produces a unified risk assessment from credit and fraud signals.

    Expected state keys
    -------------------
    validated_applicant: dict
    knowledge_context.risk_threshold: dict
    """

    def __init__(
        self,
        risk_analyzer: RiskAnalyzer | None = None,
        fraud_detector: FraudDetector | None = None,
    ) -> None:
        super().__init__("RiskAgent")
        self._risk = risk_analyzer or RiskAnalyzer()
        self._fraud = fraud_detector or FraudDetector()

    def _execute(self, state: dict[str, Any]) -> AgentResult:
        app: dict = state.get("validated_applicant", {})
        knowledge: dict = state.get("knowledge_context", {})
        threshold: dict = knowledge.get("risk_threshold", {})

        # ── Credit risk ────────────────────────────────────────────────
        risk_result = self._risk.analyze(
            credit_score=int(app.get("credit_score", 650)),
            monthly_income=float(app.get("monthly_income", 0)),
            monthly_debt=float(app.get("existing_monthly_obligations", 0)),
            employment_tenure_months=int(app.get("employment_tenure_months", 0)),
            loan_amount=float(app.get("loan_amount", 0)),
            property_value=float(app.get("property_value", 1)),
            missed_payments_12m=int(app.get("missed_payments_12m", 0)),
        )

        # ── Fraud risk ─────────────────────────────────────────────────
        fraud_result = self._fraud.detect(
            applicant_id=app.get("pan", "UNKNOWN"),
            ip_country_mismatch=bool(app.get("ip_country_mismatch", False)),
            address_change_last_30d=bool(app.get("address_change_last_30d", False)),
            multiple_applications_7d=int(app.get("multiple_applications_7d", 0)),
            income_document_inconsistency=bool(app.get("income_doc_inconsistency", False)),
            blacklist_hit=bool(app.get("blacklist_hit", False)),
            device_fingerprint_mismatch=bool(app.get("device_fp_mismatch", False)),
            velocity_flag=bool(app.get("velocity_flag", False)),
            employer_verification_failed=bool(app.get("employer_verify_failed", False)),
        )

        # ── Aggregate verdict ──────────────────────────────────────────
        auto_reject_threshold = threshold.get("auto_reject_above", 0.80)
        max_risk_score        = threshold.get("max_risk_score", 0.60)

        hard_reject = (
            fraud_result.risk_level == FraudRisk.BLOCKED
            or risk_result.score >= auto_reject_threshold
        )
        escalate = (
            not hard_reject
            and (
                risk_result.score >= max_risk_score
                or fraud_result.risk_level in {FraudRisk.SUSPECTED, FraudRisk.REVIEW}
            )
        )

        status = (
            AgentStatus.FAILED   if hard_reject   else
            AgentStatus.ESCALATE if escalate       else
            AgentStatus.SUCCESS
        )

        output = {
            "risk_score":         risk_result.score,
            "risk_band":          risk_result.band,
            "risk_reasons":       risk_result.reasons,
            "fraud_score":        fraud_result.fraud_score,
            "fraud_risk_level":   fraud_result.risk_level,
            "fraud_signals":      [
                {"id": s.signal_id, "triggered": s.triggered, "desc": s.description}
                for s in fraud_result.signals
            ],
            "fraud_action":       fraud_result.recommended_action,
            "hard_reject":        hard_reject,
            "escalate_to_review": escalate,
            "combined_risk":      self._combined(risk_result.score, fraud_result.fraud_score),
        }

        errors: list[str] = []
        if hard_reject:
            errors.append(
                f"Auto-reject: risk_score={risk_result.score} "
                f"fraud_level={fraud_result.risk_level}"
            )

        return AgentResult(
            agent_name=self.name,
            status=status,
            output=output,
            errors=errors,
        )

    @staticmethod
    def _combined(risk: float, fraud: float) -> float:
        """Weighted combination: credit risk 60 %, fraud risk 40 %."""
        return round(risk * 0.60 + fraud * 0.40, 4)
