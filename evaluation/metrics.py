"""Metrics calculator — accuracy, precision, recall, F1, hallucination, compliance, agent success."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class EvaluationResult:
    accuracy:              float
    precision:             float
    recall:                float
    f1_score:              float
    response_time_p50_ms:  float
    response_time_p95_ms:  float
    hallucination_rate:    float
    compliance_score:      float
    agent_success_rate:    float
    total_cases:           int
    passed_cases:          int
    failed_cases:          int
    details:               list[dict[str, Any]] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"Cases {self.total_cases} | "
            f"Accuracy {self.accuracy:.3f} | "
            f"Precision {self.precision:.3f} | "
            f"Recall {self.recall:.3f} | "
            f"F1 {self.f1_score:.3f} | "
            f"Hallucination {self.hallucination_rate:.3f} | "
            f"Compliance {self.compliance_score:.3f} | "
            f"AgentSuccess {self.agent_success_rate:.3f} | "
            f"P50 {self.response_time_p50_ms:.1f}ms | "
            f"P95 {self.response_time_p95_ms:.1f}ms"
        )


class MetricsCalculator:
    """Computes all evaluation KPIs from a list of (expected, actual) result pairs."""

    def calculate(self, cases: list[dict[str, Any]]) -> EvaluationResult:
        if not cases:
            return self._zero_result()

        # Classification metrics (decision prediction)
        tp = fp = tn = fn = 0
        response_times: list[float] = []
        hallucination_flags: list[bool] = []
        compliance_scores: list[float] = []
        agent_success_flags: list[bool] = []
        details: list[dict] = []

        for case in cases:
            expected = str(case.get("expected_decision", "")).upper()
            actual   = str(case.get("actual_decision",   "")).upper()
            rt       = float(case.get("response_time_ms", 0))
            hall     = bool(case.get("hallucination_detected", False))
            comp     = float(case.get("compliance_score", 1.0))
            a_succ   = bool(case.get("agent_success", True))

            response_times.append(rt)
            hallucination_flags.append(hall)
            compliance_scores.append(comp)
            agent_success_flags.append(a_succ)

            # Binary: APPROVED = positive, else negative
            pred_pos  = actual   == "APPROVED"
            label_pos = expected == "APPROVED"

            if pred_pos and label_pos:       tp += 1
            elif pred_pos and not label_pos: fp += 1
            elif not pred_pos and label_pos: fn += 1
            else:                            tn += 1

            details.append({
                "case_id":  case.get("case_id", ""),
                "expected": expected,
                "actual":   actual,
                "match":    expected == actual,
                "rt_ms":    rt,
            })

        total = len(cases)
        correct = tp + tn
        accuracy  = correct / total
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall    = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1        = (
            2 * precision * recall / (precision + recall)
            if (precision + recall) > 0 else 0.0
        )

        sorted_rt = sorted(response_times)
        p50 = _percentile(sorted_rt, 50)
        p95 = _percentile(sorted_rt, 95)

        hall_rate   = sum(hallucination_flags) / total
        comp_avg    = sum(compliance_scores)   / total
        agent_succ  = sum(agent_success_flags) / total

        passed = sum(1 for d in details if d["match"])

        return EvaluationResult(
            accuracy=round(accuracy, 4),
            precision=round(precision, 4),
            recall=round(recall, 4),
            f1_score=round(f1, 4),
            response_time_p50_ms=round(p50, 2),
            response_time_p95_ms=round(p95, 2),
            hallucination_rate=round(hall_rate, 4),
            compliance_score=round(comp_avg, 4),
            agent_success_rate=round(agent_succ, 4),
            total_cases=total,
            passed_cases=passed,
            failed_cases=total - passed,
            details=details,
        )

    @staticmethod
    def _zero_result() -> EvaluationResult:
        return EvaluationResult(
            accuracy=0, precision=0, recall=0, f1_score=0,
            response_time_p50_ms=0, response_time_p95_ms=0,
            hallucination_rate=0, compliance_score=0, agent_success_rate=0,
            total_cases=0, passed_cases=0, failed_cases=0,
        )


def _percentile(sorted_data: list[float], pct: int) -> float:
    if not sorted_data:
        return 0.0
    idx = int(len(sorted_data) * pct / 100)
    idx = min(idx, len(sorted_data) - 1)
    return sorted_data[idx]
