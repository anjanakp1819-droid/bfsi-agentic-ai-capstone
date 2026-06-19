"""Unit test stubs for Phase 12 evaluation framework."""
import pytest
from evaluation.metrics import MetricsCalculator, EvaluationResult
from evaluation.dataset import EvalDataset, EvalCase
from evaluation.runner import EvaluationRunner
from evaluation.hallucination import HallucinationDetector


# ── MetricsCalculator ─────────────────────────────────────────────────

class TestMetricsCalculator:
    def setup_method(self):
        self.calc = MetricsCalculator()

    def _cases(self, pairs: list[tuple[str, str]], rt: float = 200.0) -> list[dict]:
        return [
            {"case_id": str(i), "expected_decision": e, "actual_decision": a,
             "response_time_ms": rt, "hallucination_detected": False,
             "compliance_score": 1.0, "agent_success": True}
            for i, (e, a) in enumerate(pairs)
        ]

    def test_perfect_accuracy(self):
        cases = self._cases([("APPROVED", "APPROVED"), ("REJECTED", "REJECTED")])
        r = self.calc.calculate(cases)
        assert r.accuracy == pytest.approx(1.0)

    def test_zero_accuracy(self):
        cases = self._cases([("APPROVED", "REJECTED"), ("REJECTED", "APPROVED")])
        r = self.calc.calculate(cases)
        assert r.accuracy == pytest.approx(0.0)

    def test_f1_balanced(self):
        cases = self._cases([
            ("APPROVED", "APPROVED"), ("APPROVED", "APPROVED"),
            ("REJECTED", "REJECTED"), ("APPROVED", "REJECTED"),
        ])
        r = self.calc.calculate(cases)
        assert 0 < r.f1_score <= 1.0

    def test_precision_no_false_positives(self):
        cases = self._cases([("APPROVED", "APPROVED"), ("REJECTED", "REJECTED")])
        r = self.calc.calculate(cases)
        assert r.precision == pytest.approx(1.0)

    def test_recall_no_false_negatives(self):
        cases = self._cases([("APPROVED", "APPROVED")])
        r = self.calc.calculate(cases)
        assert r.recall == pytest.approx(1.0)

    def test_hallucination_rate(self):
        cases = self._cases([("APPROVED", "APPROVED")] * 3)
        cases[0]["hallucination_detected"] = True
        r = self.calc.calculate(cases)
        assert r.hallucination_rate == pytest.approx(1/3)

    def test_response_time_percentiles(self):
        cases = self._cases([("APPROVED", "APPROVED")] * 10)
        for i, c in enumerate(cases):
            c["response_time_ms"] = float((i + 1) * 100)
        r = self.calc.calculate(cases)
        assert r.response_time_p50_ms <= r.response_time_p95_ms

    def test_empty_cases_returns_zeros(self):
        r = self.calc.calculate([])
        assert r.accuracy == 0
        assert r.total_cases == 0

    def test_summary_string_not_empty(self):
        r = self.calc.calculate(self._cases([("APPROVED", "APPROVED")]))
        assert len(r.summary()) > 0


# ── EvalDataset ───────────────────────────────────────────────────────

class TestEvalDataset:
    def setup_method(self):
        self.ds = EvalDataset()

    def test_default_cases_loaded(self):
        assert len(self.ds) == 10

    def test_all_cases_have_valid_decisions(self):
        valid = {"APPROVED", "REJECTED", "REFERRED"}
        for c in self.ds:
            assert c.expected_decision in valid

    def test_filter_by_tag(self):
        happy = self.ds.filter_by_tag("happy_path")
        assert len(happy) >= 1
        assert all("happy_path" in c.tags for c in happy)

    def test_fraud_cases_tagged(self):
        fraud = self.ds.filter_by_tag("fraud")
        assert len(fraud) >= 1

    def test_to_dicts(self):
        dicts = self.ds.to_dicts()
        assert "applicant" in dicts[0]
        assert "expected_decision" in dicts[0]


# ── HallucinationDetector ─────────────────────────────────────────────

class TestHallucinationDetector:
    def setup_method(self):
        self.det = HallucinationDetector()

    def _clean_state(self):
        return {
            "decision": "APPROVED", "approval_score": 0.78,
            "risk_score": 0.22, "fraud_score": 0.0,
            "combined_risk": 0.13, "compliance_score": 1.0,
            "affordability_score": 0.80, "risk_band": "LOW",
            "emi": 35_000.0, "reasons": [], "errors": [],
        }

    def test_clean_state_no_hallucination(self):
        assert self.det.detect(self._clean_state()) is False

    def test_out_of_range_score_flagged(self):
        s = {**self._clean_state(), "risk_score": 1.5}
        assert self.det.detect(s) is True

    def test_approved_with_low_score_flagged(self):
        s = {**self._clean_state(), "approval_score": 0.2}
        assert self.det.detect(s) is True

    def test_rejected_with_no_reasons_flagged(self):
        s = {**self._clean_state(), "decision": "REJECTED",
             "approval_score": 0.1, "reasons": [], "errors": []}
        assert self.det.detect(s) is True

    def test_wrong_risk_band_flagged(self):
        s = {**self._clean_state(), "risk_score": 0.80, "risk_band": "LOW"}
        assert self.det.detect(s) is True


# ── EvaluationRunner (stub mode — no WorkflowRunner) ─────────────────

class TestEvaluationRunner:
    def test_stub_mode_perfect_score(self):
        ev = EvaluationRunner(workflow_runner=None)
        result = ev.run()
        assert result.accuracy == pytest.approx(1.0)
        assert result.total_cases == 10

    def test_tag_filter_reduces_cases(self):
        ev = EvaluationRunner(workflow_runner=None)
        result = ev.run(tag_filter="happy_path")
        assert result.total_cases < 10

    def test_save_creates_json(self, tmp_path):
        ev = EvaluationRunner(workflow_runner=None)
        out = tmp_path / "results.json"
        ev.run_and_save(str(out))
        assert out.exists()
        import json
        data = json.loads(out.read_text())
        assert "metrics" in data
