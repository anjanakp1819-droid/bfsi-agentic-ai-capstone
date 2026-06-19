"""Unit test stubs for Phase 3 agents."""
import pytest
from agents.base_agent import AgentStatus
from agents.customer_agent import CustomerAgent
from agents.knowledge_agent import KnowledgeAgent
from agents.risk_agent import RiskAgent


# ── CustomerAgent ─────────────────────────────────────────────────────

VALID_APPLICANT = {
    "name": "Rajesh Kumar",
    "pan": "ABCDE1234F",
    "aadhaar": "123456789012",
    "phone": "9876543210",
    "age": 35,
    "annual_income": 1_200_000,
    "loan_amount": 3_000_000,
    "loan_purpose": "HOME",
    "property_value": 5_000_000,
    "employment_type": "SALARIED",
    "employment_tenure_months": 60,
    "state_code": "MH",
    "kyc_verified": True,
    "credit_score": 760,
}


class TestCustomerAgent:
    def setup_method(self):
        self.agent = CustomerAgent()

    def test_valid_applicant_succeeds(self):
        result = self.agent.run({"applicant": VALID_APPLICANT})
        assert result.status == AgentStatus.SUCCESS
        assert result.output["customer_profile_ready"] is True

    def test_missing_required_field_fails(self):
        bad = {k: v for k, v in VALID_APPLICANT.items() if k != "pan"}
        result = self.agent.run({"applicant": bad})
        assert result.status == AgentStatus.FAILED

    def test_invalid_pan_fails(self):
        bad = {**VALID_APPLICANT, "pan": "INVALID"}
        result = self.agent.run({"applicant": bad})
        assert result.status == AgentStatus.FAILED
        assert any("PAN" in e for e in result.errors)

    def test_monthly_income_derived(self):
        result = self.agent.run({"applicant": VALID_APPLICANT})
        assert result.output["validated_applicant"]["monthly_income"] == pytest.approx(100_000)


# ── KnowledgeAgent ────────────────────────────────────────────────────

class TestKnowledgeAgent:
    def setup_method(self):
        self.agent = KnowledgeAgent()  # no deps → stub mode

    def test_returns_knowledge_context(self):
        state = {"validated_applicant": {**VALID_APPLICANT, "monthly_income": 100_000}}
        result = self.agent.run(state)
        assert result.status in {AgentStatus.SUCCESS, AgentStatus.PARTIAL}
        assert "knowledge_context" in result.output

    def test_risk_threshold_populated(self):
        state = {"validated_applicant": {**VALID_APPLICANT, "monthly_income": 100_000}}
        result = self.agent.run(state)
        ctx = result.output["knowledge_context"]
        assert "risk_threshold" in ctx
        assert "max_risk_score" in ctx["risk_threshold"]


# ── RiskAgent ─────────────────────────────────────────────────────────

class TestRiskAgent:
    def setup_method(self):
        self.agent = RiskAgent()

    def _state(self, overrides: dict | None = None) -> dict:
        app = {
            **VALID_APPLICANT,
            "monthly_income": 100_000,
            "credit_score": 760,
        }
        if overrides:
            app.update(overrides)
        return {
            "validated_applicant": app,
            "knowledge_context": {
                "risk_threshold": {"max_risk_score": 0.60, "auto_reject_above": 0.80}
            },
        }

    def test_low_risk_prime_applicant(self):
        result = self.agent.run(self._state())
        assert result.status == AgentStatus.SUCCESS
        assert result.output["hard_reject"] is False

    def test_blacklist_causes_hard_reject(self):
        result = self.agent.run(self._state({"blacklist_hit": True}))
        assert result.status == AgentStatus.FAILED
        assert result.output["hard_reject"] is True

    def test_combined_score_formula(self):
        result = self.agent.run(self._state())
        r = result.output["risk_score"]
        f = result.output["fraud_score"]
        expected = round(r * 0.60 + f * 0.40, 4)
        assert result.output["combined_risk"] == pytest.approx(expected)
