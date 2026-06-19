"""Unit test stubs for Phase 14 FastAPI layer."""
import pytest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    with patch("workflow.runner.WorkflowRunner") as mock_runner_cls, \
         patch("governance.human_review.HumanReviewWorkflow"), \
         patch("governance.access_control.AccessController") as mock_ac_cls, \
         patch("governance.explainability.Explainer"), \
         patch("observability.tracer.init_tracer"):

        # AccessController: permit everything in tests
        mock_ac = MagicMock()
        mock_ac.require.return_value = None
        mock_ac_cls.return_value = mock_ac

        # WorkflowRunner: return a canned APPROVED state
        mock_runner = MagicMock()
        mock_runner.run.return_value = {
            "workflow_status":    "COMPLETED",
            "decision":           "APPROVED",
            "approval_score":     0.78,
            "risk_score":         0.22,
            "fraud_score":        0.0,
            "compliance_score":   1.0,
            "affordability_score": 0.80,
            "emi":                34_600.0,
            "tenure_months":      240,
            "recommended_loan":   5_000_000.0,
            "conditions":         ["Property valuation required."],
            "reasons":            [],
            "compliance_warnings": [],
            "audit_record_id":    "audit-abc-123",
            "awaiting_human_review": False,
            "triage_packet":      None,
            "errors":             [],
            "agent_trace":        ["CustomerAgent", "KnowledgeAgent",
                                   "RiskAgent", "ComplianceAgent",
                                   "DecisionAgent", "AuditAgent"],
        }
        mock_runner_cls.return_value = mock_runner

        from api.main import app
        with TestClient(app) as c:
            yield c


VALID_PAYLOAD = {
    "applicant": {
        "name": "API Test User", "pan": "APITE1234T",
        "age": 35, "annual_income": 2400000.0,
        "loan_amount": 5000000.0, "property_value": 9000000.0,
        "loan_purpose": "HOME", "employment_type": "SALARIED",
        "employment_tenure_months": 84, "state_code": "MH",
        "kyc_verified": True, "credit_score": 820,
        "existing_monthly_obligations": 10000.0,
        "monthly_expenses": 20000.0, "missed_payments_12m": 0,
        "has_existing_default": False, "tenure_months": 240,
        "interest_rate": 8.5,
    },
    "requester_role": "analyst",
}


class TestHealthEndpoint:
    def test_health_ok(self, client):
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"


class TestLoanApply:
    def test_successful_application(self, client):
        r = client.post("/api/v1/loan/apply", json=VALID_PAYLOAD)
        assert r.status_code == 200
        body = r.json()
        assert body["decision"] == "APPROVED"
        assert body["audit_record_id"] == "audit-abc-123"

    def test_agent_trace_returned(self, client):
        r = client.post("/api/v1/loan/apply", json=VALID_PAYLOAD)
        assert "CustomerAgent" in r.json()["agent_trace"]

    def test_invalid_loan_purpose_rejected(self, client):
        bad = {**VALID_PAYLOAD,
               "applicant": {**VALID_PAYLOAD["applicant"], "loan_purpose": "GAMBLING"}}
        r = client.post("/api/v1/loan/apply", json=bad)
        assert r.status_code == 422

    def test_missing_pan_rejected(self, client):
        bad = {**VALID_PAYLOAD,
               "applicant": {k: v for k, v in VALID_PAYLOAD["applicant"].items() if k != "pan"}}
        r = client.post("/api/v1/loan/apply", json=bad)
        assert r.status_code == 422

    def test_response_time_header_present(self, client):
        r = client.post("/api/v1/loan/apply", json=VALID_PAYLOAD)
        assert "X-Response-Time-Ms" in r.headers


class TestHumanReview:
    def test_invalid_decision_rejected(self, client):
        r = client.post("/api/v1/review/resolve", json={
            "review_id": "some-id", "reviewer": "u1",
            "decision": "MAYBE", "notes": "",
        })
        assert r.status_code == 422
