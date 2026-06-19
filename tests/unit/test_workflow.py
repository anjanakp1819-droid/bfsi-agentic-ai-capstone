"""Unit test stubs for Phase 5 workflow."""
import pytest
from unittest.mock import MagicMock, patch

from workflow.state import initial_state, LoanState
from workflow.hook_runner import HookRunner
from workflow.runner import WorkflowRunner


VALID_APPLICANT = {
    "name": "Arjun Mehta", "pan": "CDEFG1234H",
    "age": 38, "annual_income": 2_000_000, "monthly_income": 166_667,
    "loan_amount": 5_000_000, "loan_purpose": "HOME",
    "property_value": 8_000_000, "employment_type": "SALARIED",
    "employment_tenure_months": 96, "state_code": "MH",
    "kyc_verified": True, "credit_score": 800,
    "existing_monthly_obligations": 15_000,
    "monthly_expenses": 25_000, "missed_payments_12m": 0,
    "has_existing_default": False, "tenure_months": 240,
    "interest_rate": 8.5,
}


# ── initial_state ─────────────────────────────────────────────────────

class TestInitialState:
    def test_sets_running_status(self):
        s = initial_state(VALID_APPLICANT)
        assert s["workflow_status"] == "RUNNING"

    def test_applicant_preserved(self):
        s = initial_state(VALID_APPLICANT)
        assert s["applicant"] == VALID_APPLICANT

    def test_default_flags_false(self):
        s = initial_state(VALID_APPLICANT)
        assert s["hard_reject"] is False
        assert s["escalate_to_review"] is False


# ── HookRunner ────────────────────────────────────────────────────────

class TestHookRunner:
    def test_pre_hooks_run_in_order(self):
        calls = []
        def h1(s): calls.append(1); return s
        def h2(s): calls.append(2); return s
        runner = HookRunner(pre_hooks=[h1, h2])
        runner.run_pre({})
        assert calls == [1, 2]

    def test_failing_hook_appends_error(self):
        def bad_hook(s): raise ValueError("boom")
        runner = HookRunner(pre_hooks=[bad_hook])
        result = runner.run_pre({})
        assert any("boom" in e for e in result.get("errors", []))

    def test_post_hooks_run(self):
        called = []
        def h(s): called.append(True); return s
        runner = HookRunner(post_hooks=[h])
        runner.run_post({})
        assert called


# ── WorkflowRunner (integration-lite) ────────────────────────────────

class TestWorkflowRunner:
    def test_end_to_end_happy_path(self):
        runner = WorkflowRunner()
        result = runner.run(VALID_APPLICANT)
        assert result["workflow_status"] in {"COMPLETED", "AWAITING_HUMAN"}
        assert result.get("decision") in {"APPROVED", "REJECTED", "REFERRED"}

    def test_invalid_applicant_fails_gracefully(self):
        runner = WorkflowRunner()
        result = runner.run({"name": "Bad Input"})  # missing required fields
        assert result["workflow_status"] in {"FAILED", "COMPLETED"}

    def test_pre_hook_abort_skips_graph(self):
        def killer(s):
            s["workflow_status"] = "FAILED"
            return s
        runner = WorkflowRunner(hook_runner=HookRunner(pre_hooks=[killer]))
        result = runner.run(VALID_APPLICANT)
        assert result["workflow_status"] == "FAILED"
        assert "decision" not in result or result.get("decision") is None
