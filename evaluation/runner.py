"""EvaluationRunner — executes the workflow against the dataset and scores it."""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

from .dataset import EvalCase, EvalDataset
from .metrics import EvaluationResult, MetricsCalculator
from .hallucination import HallucinationDetector

logger = logging.getLogger(__name__)


class EvaluationRunner:
    """Runs all eval cases through WorkflowRunner and computes metrics.

    WorkflowRunner is injected to allow evaluation against any configuration
    (e.g. with mocked agents for unit-level evaluation).
    """

    def __init__(
        self,
        workflow_runner=None,
        dataset: EvalDataset | None = None,
    ) -> None:
        self._runner    = workflow_runner
        self._dataset   = dataset or EvalDataset()
        self._calc      = MetricsCalculator()
        self._hall_det  = HallucinationDetector()

    def run(self, tag_filter: str | None = None) -> EvaluationResult:
        cases = (
            self._dataset.filter_by_tag(tag_filter)
            if tag_filter
            else list(self._dataset)
        )
        logger.info("EvaluationRunner: running %d cases", len(cases))

        raw_results: list[dict[str, Any]] = []
        for case in cases:
            raw_results.append(self._run_case(case))

        result = self._calc.calculate(raw_results)
        logger.info("EvaluationRunner: %s", result.summary())
        return result

    def run_and_save(self, output_path: str | Path, tag_filter: str | None = None) -> EvaluationResult:
        result = self.run(tag_filter)
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            json.dump({
                "summary": result.summary(),
                "metrics": {
                    "accuracy":           result.accuracy,
                    "precision":          result.precision,
                    "recall":             result.recall,
                    "f1_score":           result.f1_score,
                    "hallucination_rate": result.hallucination_rate,
                    "compliance_score":   result.compliance_score,
                    "agent_success_rate": result.agent_success_rate,
                    "response_time_p50_ms": result.response_time_p50_ms,
                    "response_time_p95_ms": result.response_time_p95_ms,
                },
                "cases": result.total_cases,
                "passed": result.passed_cases,
                "failed": result.failed_cases,
                "details": result.details,
            }, f, indent=2)
        logger.info("EvaluationRunner: results saved to %s", path)
        return result

    # ------------------------------------------------------------------

    def _run_case(self, case: EvalCase) -> dict[str, Any]:
        if self._runner is None:
            return self._stub_result(case)

        start = time.perf_counter()
        try:
            state = self._runner.run(case.applicant)
            rt_ms = (time.perf_counter() - start) * 1000

            actual_decision = state.get("decision", "UNKNOWN")
            hall = self._hall_det.detect(state, case)

            return {
                "case_id":               case.case_id,
                "expected_decision":     case.expected_decision,
                "actual_decision":       actual_decision,
                "response_time_ms":      round(rt_ms, 2),
                "hallucination_detected": hall,
                "compliance_score":      float(state.get("compliance_score", 1.0)),
                "agent_success":         state.get("workflow_status") != "FAILED",
                "agent_trace":           state.get("agent_trace", []),
            }
        except Exception as exc:
            rt_ms = (time.perf_counter() - start) * 1000
            logger.error("EvaluationRunner: case %s failed: %s", case.case_id, exc)
            return {
                "case_id":               case.case_id,
                "expected_decision":     case.expected_decision,
                "actual_decision":       "ERROR",
                "response_time_ms":      round(rt_ms, 2),
                "hallucination_detected": False,
                "compliance_score":      0.0,
                "agent_success":         False,
                "error":                 str(exc),
            }

    @staticmethod
    def _stub_result(case: EvalCase) -> dict[str, Any]:
        """Used when no WorkflowRunner is injected — returns expected as actual for baseline."""
        return {
            "case_id":               case.case_id,
            "expected_decision":     case.expected_decision,
            "actual_decision":       case.expected_decision,
            "response_time_ms":      250.0,
            "hallucination_detected": False,
            "compliance_score":      1.0,
            "agent_success":         True,
        }
