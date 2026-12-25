# scripts/run_evaluation.py
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.evaluation.runner import EvaluationRunner
from app.evaluation.workflow_runner import workflow_runner, baseline_runner
from app.evaluation.cases import TEST_CASES, SECURITY_CASES, ERROR_CASES

def main():
    runner = EvaluationRunner(
        workflow_runner=workflow_runner,
        baseline_runner=baseline_runner,
    )

    print("=" * 60)
    print("CHẠY EVALUATION - 30 TEST CASES")
    print("=" * 60)
    metrics = runner.run_all(TEST_CASES)
    print("\n=== KẾT QUẢ WORKFLOW ===")
    print(f"Workflow Success Rate: {metrics['workflow_success_rate']}%")
    print(f"Avg Latency: {metrics['avg_latency_sec']}s")
    print("\nTheo từng nhóm:")
    for cat, data in metrics["by_category"].items():
        print(f"  {cat}: {data['success_rate']}% ({data['success']}/{data['total']})")

    print("\n" + "=" * 60)
    print("SO SÁNH VỚI BASELINE")
    print("=" * 60)
    comparison = runner.compare_with_baseline(TEST_CASES[:10])
    print(f"Workflow: {comparison['workflow_success_rate']}%")
    print(f"Baseline: {comparison['baseline_success_rate']}%")

if __name__ == "__main__":
    main()