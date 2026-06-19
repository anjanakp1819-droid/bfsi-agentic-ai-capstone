"""Unit test stubs for Phase 7 governance modules."""
import pytest
from governance.pii_detection import PIIDetector
from governance.data_classification import DataClassifier, Tier
from governance.access_control import AccessController, Permission
from governance.explainability import Explainer
from governance.human_review import HumanReviewWorkflow, ReviewDecision


# ── PIIDetector ───────────────────────────────────────────────────────

class TestPIIDetector:
    def setup_method(self):
        self.detector = PIIDetector()

    def test_pan_masked(self):
        r = self.detector.scan({"pan": "ABCDE1234F"})
        assert "XXXXX" in r.sanitised["pan"]
        assert r.has_restricted is True

    def test_aadhaar_masked(self):
        r = self.detector.scan({"aadhaar": "123456789012"})
        assert "XXXX" in r.sanitised["aadhaar"]

    def test_phone_in_freetext_masked(self):
        r = self.detector.scan({"notes": "Call me on 9876543210 please"})
        assert "9876543210" not in r.sanitised["notes"]

    def test_clean_data_no_matches(self):
        r = self.detector.scan({"loan_purpose": "HOME", "state_code": "MH"})
        assert r.matches == []
        assert r.has_restricted is False


# ── DataClassifier ────────────────────────────────────────────────────

class TestDataClassifier:
    def setup_method(self):
        self.clf = DataClassifier()

    def test_pan_triggers_restricted(self):
        r = self.clf.classify({"pan": "ABCDE1234F", "loan_purpose": "HOME"})
        assert r.tier == Tier.RESTRICTED

    def test_public_data_internal(self):
        r = self.clf.classify({"loan_purpose": "HOME", "state_code": "MH"})
        assert r.tier == Tier.INTERNAL

    def test_enforce_strips_restricted_for_analyst(self):
        data = {"pan": "ABCDE1234F", "decision": "APPROVED", "loan_purpose": "HOME"}
        filtered = self.clf.enforce(data, Tier.CONFIDENTIAL)
        assert "pan" not in filtered
        assert "decision" in filtered


# ── AccessController ──────────────────────────────────────────────────

class TestAccessController:
    def setup_method(self):
        self.ac = AccessController()

    def test_analyst_can_initiate(self):
        d = self.ac.check("analyst", Permission.INITIATE_WORKFLOW)
        assert d.granted is True

    def test_analyst_cannot_override(self):
        d = self.ac.check("analyst", Permission.OVERRIDE_DECISION)
        assert d.granted is False

    def test_underwriter_can_override(self):
        d = self.ac.check("underwriter", Permission.OVERRIDE_DECISION)
        assert d.granted is True

    def test_admin_has_all_permissions(self):
        for perm in Permission:
            assert self.ac.check("admin", perm).granted is True

    def test_require_raises_on_deny(self):
        with pytest.raises(PermissionError):
            self.ac.require("analyst", Permission.OVERRIDE_DECISION)

    def test_filter_state_hides_pii_from_analyst(self):
        state = {"pan": "ABCDE1234F", "decision": "APPROVED", "name": "Raj"}
        filtered = self.ac.filter_state(state, "analyst")
        assert "pan" not in filtered
        assert "decision" in filtered


# ── Explainer ─────────────────────────────────────────────────────────

class TestExplainer:
    def setup_method(self):
        self.explainer = Explainer()

    def _state(self, decision="APPROVED"):
        return {
            "decision": decision, "approval_score": 0.74,
            "risk_score": 0.22, "fraud_score": 0.0,
            "compliance_score": 1.0, "affordability_score": 0.80,
            "dti_ratio": 0.28, "conditions": ["Property valuation required."],
            "validated_applicant": {"credit_score": 780, "loan_purpose": "HOME"},
            "compliance_violations": [],
        }

    def test_approved_report_has_plain_english(self):
        r = self.explainer.explain(self._state("APPROVED"))
        assert "approved" in r.plain_english.lower()

    def test_rejected_cites_adverse_factors(self):
        r = self.explainer.explain(self._state("REJECTED"))
        assert "unable" in r.plain_english.lower()

    def test_key_factors_non_empty(self):
        r = self.explainer.explain(self._state())
        assert len(r.key_factors) > 0

    def test_policy_references_populated(self):
        r = self.explainer.explain(self._state())
        assert len(r.policy_references) > 0


# ── HumanReviewWorkflow ───────────────────────────────────────────────

class TestHumanReviewWorkflow:
    def setup_method(self):
        self.workflow = HumanReviewWorkflow()  # in-memory store

    def _packet(self):
        return {"priority": "P2", "summary": "Borderline risk", "sla_hours": 24,
                "checklist": [], "applicant_ref": "ABCDE1234F"}

    def test_create_returns_review_id(self):
        req = self.workflow.create_review(self._packet())
        assert req.review_id
        assert req.status == "PENDING"

    def test_resolve_approve(self):
        req = self.workflow.create_review(self._packet())
        result = self.workflow.resolve(req.review_id, "underwriter1",
                                       ReviewDecision.APPROVE, "Manually verified income.")
        assert result.final_loan_decision == "APPROVED"
        assert result.override_applied is True

    def test_resolve_reject(self):
        req = self.workflow.create_review(self._packet())
        result = self.workflow.resolve(req.review_id, "underwriter1",
                                       ReviewDecision.REJECT, "Documents forged.")
        assert result.final_loan_decision == "REJECTED"

    def test_double_resolve_raises(self):
        req = self.workflow.create_review(self._packet())
        self.workflow.resolve(req.review_id, "u1", ReviewDecision.APPROVE)
        with pytest.raises(ValueError):
            self.workflow.resolve(req.review_id, "u2", ReviewDecision.REJECT)

    def test_apply_override_updates_state(self):
        req = self.workflow.create_review(self._packet())
        result = self.workflow.resolve(req.review_id, "u1", ReviewDecision.APPROVE)
        state = {"decision": "REFERRED", "awaiting_human_review": True,
                 "workflow_status": "AWAITING_HUMAN", "reasons": []}
        updated = HumanReviewWorkflow.apply_override(state, result)
        assert updated["decision"] == "APPROVED"
        assert updated["human_override"] is True
        assert updated["workflow_status"] == "COMPLETED"
