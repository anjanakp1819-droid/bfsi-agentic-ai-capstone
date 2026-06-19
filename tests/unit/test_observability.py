"""Unit test stubs for Phase 11 observability modules."""
import pytest
from unittest.mock import MagicMock, patch

from observability.tracer import get_tracer, span, _NoOpTracer, _NoOpSpan
from observability.agent_monitor import AgentMonitor
from observability.token_monitor import TokenMonitor, TokenUsage
from observability.audit_trail import AuditTrail


# ── Tracer ────────────────────────────────────────────────────────────

class TestTracer:
    def test_get_tracer_returns_something(self):
        t = get_tracer()
        assert t is not None

    def test_span_context_manager_no_crash(self):
        with span("test.span", attributes={"key": "value"}) as s:
            assert s is not None

    def test_noop_tracer_safe(self):
        t = _NoOpTracer()
        with t.start_as_current_span("test"):
            pass  # must not raise

    def test_noop_span_safe(self):
        s = _NoOpSpan()
        s.set_attribute("k", "v")
        s.set_status("OK")
        s.record_exception(Exception("test"))


# ── AgentMonitor ──────────────────────────────────────────────────────

class TestAgentMonitor:
    def setup_method(self):
        self.monitor = AgentMonitor()

    def test_run_returns_agent_result(self):
        mock_agent = MagicMock()
        mock_agent.name = "TestAgent"
        mock_agent.run.return_value = MagicMock(status="SUCCESS")
        result = self.monitor.run(mock_agent, {"validated_applicant": {}})
        assert result is not None
        mock_agent.run.assert_called_once()

    def test_instrument_decorator_calls_fn(self):
        called = []

        @self.monitor.instrument("MockAgent")
        def my_fn(x):
            called.append(x)
            return x * 2

        assert my_fn(5) == 10
        assert called == [5]

    def test_exception_propagates(self):
        mock_agent = MagicMock()
        mock_agent.name = "BadAgent"
        mock_agent.run.side_effect = RuntimeError("kaboom")
        with pytest.raises(RuntimeError):
            self.monitor.run(mock_agent, {})


# ── TokenMonitor ──────────────────────────────────────────────────────

class TestTokenMonitor:
    def setup_method(self):
        self.monitor = TokenMonitor()

    def test_record_stores_usage(self):
        u = self.monitor.record("RiskAgent", 500, 150)
        assert u.total_tokens == 650
        assert u.agent == "RiskAgent"

    def test_cost_calculated(self):
        u = self.monitor.record("DecisionAgent", 1000, 500)
        assert u.cost_usd > 0

    def test_summary_aggregates_correctly(self):
        self.monitor.record("AgentA", 300, 100, workflow_id="wf1")
        self.monitor.record("AgentB", 200, 50,  workflow_id="wf1")
        s = self.monitor.summary("wf1")
        assert s.total_prompt == 500
        assert s.total_completion == 150
        assert "AgentA" in s.by_agent

    def test_reset_clears_records(self):
        self.monitor.record("X", 100, 50)
        self.monitor.reset()
        s = self.monitor.summary()
        assert s.total_tokens == 0

    def test_record_from_result_noop_on_empty(self):
        result = self.monitor.record_from_result("AgentZ", {})
        assert result is None


# ── AuditTrail ────────────────────────────────────────────────────────

class TestAuditTrail:
    def setup_method(self):
        self.trail = AuditTrail()

    def test_workflow_start_logged(self):
        self.trail.log_workflow_start("wf-001", "ABCDE1234F", "HOME")
        entries = self.trail.entries_for("wf-001")
        assert len(entries) == 1
        assert entries[0].event_type == "WORKFLOW_START"

    def test_agent_run_logged(self):
        self.trail.log_agent_run("wf-002", "RiskAgent", "SUCCESS", 123.4)
        entries = self.trail.entries_for("wf-002")
        assert entries[0].agent == "RiskAgent"

    def test_decision_logged(self):
        self.trail.log_decision("wf-003", "APPROVED", 0.78, 0.22, 0.0, [])
        entries = self.trail.entries_for("wf-003")
        assert entries[0].event_type == "DECISION"
        assert entries[0].details["approval_score"] == 0.78

    def test_override_logged(self):
        self.trail.log_human_override("wf-004", "u1", "REFERRED", "APPROVED", "docs verified")
        entries = self.trail.entries_for("wf-004")
        assert entries[0].event_type == "OVERRIDE"
        assert entries[0].details["override_decision"] == "APPROVED"

    def test_to_dict_list(self):
        self.trail.log_workflow_start("wf-005", "X", "HOME")
        d = self.trail.to_dict_list("wf-005")
        assert isinstance(d[0], dict)
        assert "entry_id" in d[0]

    def test_sink_called(self):
        sink = MagicMock()
        trail = AuditTrail(sink=sink)
        trail.log_workflow_start("wf-006", "Y", "PERSONAL")
        sink.assert_called_once()
