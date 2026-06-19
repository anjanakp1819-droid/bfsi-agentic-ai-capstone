"""CLI — run the evaluation suite and print results."""
import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

from evaluation.runner import EvaluationRunner
from evaluation.dataset import EvalDataset
from workflow.runner import WorkflowRunner


def main() -> None:
    dataset = EvalDataset()
    runner  = WorkflowRunner()
    ev      = EvaluationRunner(workflow_runner=runner, dataset=dataset)

    output = os.path.join(os.path.dirname(__file__), "..", "evaluation", "results.json")
    result = ev.run_and_save(output)

    print("\n" + "=" * 70)
    print("BFSI LOAN ASSISTANT — EVALUATION REPORT")
    print("=" * 70)
    print(result.summary())
    print(f"Passed: {result.passed_cases}/{result.total_cases}")
    print("=" * 70)

    if result.f1_score < 0.80:
        print("WARNING: F1 score below 0.80 threshold.")
        sys.exit(1)


if __name__ == "__main__":
    main()
