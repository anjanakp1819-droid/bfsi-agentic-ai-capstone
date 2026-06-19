"""Unit test stubs for Phase 4 agents."""
import pytest
from agents.base_agent import AgentStatus
from agents.compliance_agent import ComplianceAgent
from agents.decision_agent import DecisionAgent, DecisionOutcome
from agents.audit_agent import AuditAgent
from agents.p3_triage_agent import P3TriageAgent, TriagePriority


# ── Shared fixtures ───────────────────────────────────────────────────

CLEAN_APP = {
    "name": "Priya Sharma", "pan": "BCDFE1234G",
    "age": 32, "annual_income": 1_500_000, "monthly_income": 125_000,
    "loan_amount": 4_000_000, "loan_purpose": "HOME",
    "property_value": 6_000_000, "employment_type": "SALARIED",
    "employment_tenure_months": 72, "state_code": "KA",
    "kyc_verified": True, "credit_score": 780,
    "existing_monthly_obligations": 10_000,
    "monthly_expenses": 20_000, "missed_payments_12m": 0,
    "has_existing_default": False, "tenure_months": 240,
    "interest_rate": 8.5,
}

CLEAN_STATE = {
    "validated_applicant": CLEAN_APP,
    "knowledge_context": {
        "loan_policy": {"min_tenure_months": 12, "max_tenure_months": 360},
        "risk_threshold": {"max_risk_score": 0.60, "auto_reject_above": 0.80},
    },
    "risk_score": 0.22, "fraud_score": 0.00, "combined_risk": 0.13,
    "hard_reject": False, "escalate_to_review": False,
}


# ── ComplianceAgent ───────────────────────────────────────────────────

class TestComplianceAgent:
    def setup_method(self):
        self.agent = ComplianceAgent()

    def test_clean_applicant_passes(self):
        result = self.agent.run(CLEAN_STATE)
        assert result.status == AgentStatus.SUCCESS
        assert result.output["financially_viable"] is True

    def test_kyc_missing_fails(self):
        state = {**CLEAN_STATE, "validated_applicant": {**CLEAN_APP, "kyc_verified": False}}
        result = self.agent.run(state)
        assert result.status == AgentStatus.FAILED

    def test_output_contains_emi(self):
        result = self.agent.run(CLEAN_STATE)
        assert result.output["emi"] > 0


# ── DecisionAgent ─────────────────────────────────────────────────────

class TestDecisionAgent:
    def setup_method(self):
        self.agent = DecisionAgent()

    def _full_state(self, overrides=None):
        s = {
            **CLEAN_STATE,
            "compliance_status": "PASS",
            "financially_viable": True,
            "compliance_score": 1.0,
            "affordability_score": 0.80,
            "compliance_warnings": [],
            "dti_ratio": 0.28,
            "emi": 34_600,
            "recommended_loan": 4_000_000,
            "tenure_months": 240,
            "reasons": [],
            "conditions": [],
        }
        if overrides:
            s.update(overrides)
        return s

    def test_clean_case_approved(self):
        result = self.agent.run(self._full_state())
        assert result.output["decision"] == DecisionOutcome.APPROVED

    def test_hard_reject_blocks(self):
        result = self.agent.run(self._full_state({"hard_reject": True}))
        assert result.output["decision"] == DecisionOutcome.REJECTED

    def test_escalate_refers(self):
        result = self.agent.run(self._full_state({"escalate_to_review": True}))
        assert result.output["decision"] == DecisionOutcome.REFERRED

    def test_compliance_fail_rejects(self):
        result = self.agent.run(self._full_state({"compliance_status": "FAIL"}))
        assert result.output["decision"] == DecisionOutcome.REJECTED


# ── AuditAgent ────────────────────────────────────────────────────────

class TestAuditAgent:
    def setup_method(self):
        self.agent = AuditAgent()  # no store → log-only mode

    def test_produces_audit_record(self):
        state = {**CLEAN_STATE, "decision": "APPROVED", "approval_score": 0.78,
                 "reasons": ["Approved"], "conditions": [], "compliance_violations": []}
        result = self.agent.run(state)
        assert result.status == AgentStatus.SUCCESS
        assert "audit_record_id" in result.output

    def test_pan_is_masked(self):
        state = {**CLEAN_STATE, "decision": "APPROVED", "approval_score": 0.78,
                 "reasons": [], "conditions": [], "compliance_violations": []}
        result = self.agent.run(state)
        pan = result.output["audit_record"]["applicant_pan_masked"]
        assert "XXXXX" in pan

    def test_record_id_is_uuid(self):
        import uuid
        state = {**CLEAN_STATE, "decision": "REJECTED", "approval_score": 0.0,
                 "reasons": ["Risk"], "conditions": [], "compliance_violations": []}
        result = self.agent.run(state)
        uid = result.output["audit_record_id"]
        assert uuid.UUID(uid)  # raises if invalid


# ── P3TriageAgent ─────────────────────────────────────────────────────

class TestP3TriageAgent:
    def setup_method(self):
        self.agent = P3TriageAgent()

    def test_returns_escalate_status(self):
        result = self.agent.run({**CLEAN_STATE, "reasons": ["Borderline risk"]})
        assert result.status == AgentStatus.ESCALATE
        assert result.output["awaiting_human_review"] is True

    def test_fraud_triggers_p1(self):
        state = {**CLEAN_STATE, "fraud_score": 0.50, "reasons": ["Fraud signal"]}
        result = self.agent.run(state)
        assert result.output["triage_packet"]["priority"] == TriagePriority.P1

    def test_sla_p3_is_72h(self):
        result = self.agent.run({**CLEAN_STATE, "reasons": []})
        assert result.output["triage_packet"]["sla_hours"] == 72
