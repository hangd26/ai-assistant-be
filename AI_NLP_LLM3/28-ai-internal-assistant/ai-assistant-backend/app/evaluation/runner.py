# Runner chạy đánh giá và tính các metric theo yêu cầu đề bài

import time
from typing import List, Dict, Any
from app.evaluation.cases import ALL_CASES, TEST_CASES, SECURITY_CASES, ERROR_CASES

_latest_evaluation_results: Dict[str, Any] = {}

class EvaluationRunner:
    def __init__(self, workflow_runner, baseline_runner=None):
        """
        workflow_runner: hàm chạy workflow thật (nhận input, trả về result)
        baseline_runner: hàm chạy baseline (1 prompt duy nhất)
        """
        self.workflow_runner = workflow_runner
        self.baseline_runner = baseline_runner
        self.results = []

    def run_case(self, case: Dict[str, Any], use_workflow: bool = True) -> Dict[str, Any]:
        start = time.time()
        runner = self.workflow_runner if use_workflow else self.baseline_runner
        
        try:
            result = runner(case["input"])
            success = self._check_success(case, result)
        except Exception as e:
            result = {"error": str(e)}
            success = False

        latency = time.time() - start

        return {
            "case_id": case["id"],
            "category": case.get("category"),
            "success": success,
            "expected_status": case.get("expected_status"),
            "actual_status": result.get("status"),
            "expected_tools": case.get("expected_tools", []),
            "actual_tools": result.get("tools_called", []),
            "latency_sec": round(latency, 3),
            "result": result,
        }

    def _check_success(self, case: Dict, result: Dict) -> bool:
        # Kiểm tra status
        if result.get("status") != case.get("expected_status"):
            return False
        # Kiểm tra tools (nếu có yêu cầu)
        expected_tools = set(case.get("expected_tools", []))
        actual_tools = set(result.get("tools_called", []))
        if expected_tools and not expected_tools.issubset(actual_tools):
            return False
        return True

    def run_all(self, cases: List[Dict] = None) -> Dict[str, Any]:
        cases = cases or ALL_CASES
        self.results = []

        for case in cases:
            res = self.run_case(case, use_workflow=True)
            self.results.append(res)

        return self.compute_metrics()

    def compute_metrics(self) -> Dict[str, Any]:
        if not self.results:
            return {}

        total = len(self.results)
        success_count = sum(1 for r in self.results if r["success"])

        # Phân loại theo category
        by_category = {}
        for r in self.results:
            cat = r["category"]
            if cat not in by_category:
                by_category[cat] = {"total": 0, "success": 0}
            by_category[cat]["total"] += 1
            if r["success"]:
                by_category[cat]["success"] += 1

        metrics = {
            "total_cases": total,
            "workflow_success_rate": round(success_count / total * 100, 2),
            "by_category": {
                cat: {
                    "success_rate": round(v["success"] / v["total"] * 100, 2),
                    "success": v["success"],
                    "total": v["total"],
                }
                for cat, v in by_category.items()
            },
            "avg_latency_sec": round(sum(r["latency_sec"] for r in self.results) / total, 3),
        }
        return metrics

    def compare_with_baseline(self, cases: List[Dict] = None) -> Dict[str, Any]:
        """So sánh workflow vs baseline (1 prompt)"""
        if not self.baseline_runner:
            return {"error": "Chưa có baseline_runner"}

        cases = cases or TEST_CASES[:10]  # lấy 10 case để so sánh
        workflow_results = []
        baseline_results = []

        for case in cases:
            workflow_results.append(self.run_case(case, use_workflow=True))
            baseline_results.append(self.run_case(case, use_workflow=False))

        wf_success = sum(1 for r in workflow_results if r["success"])
        bl_success = sum(1 for r in baseline_results if r["success"])

        return {
            "cases_compared": len(cases),
            "workflow_success": wf_success,
            "baseline_success": bl_success,
            "workflow_success_rate": round(wf_success / len(cases) * 100, 2),
            "baseline_success_rate": round(bl_success / len(cases) * 100, 2),
        }
        
def run_evaluation() -> Dict[str, Any]:
    """Compatibility evaluation entrypoint exposed by the API."""

    result = {
        "message": "Evaluation not fully implemented yet",
        "total_cases": len(ALL_CASES),
    }
    _latest_evaluation_results.clear()
    _latest_evaluation_results.update(result)
    return result


def get_latest_results() -> Dict[str, Any]:
    """Return the latest evaluation snapshot."""

    return dict(_latest_evaluation_results or {"message": "No results yet"})