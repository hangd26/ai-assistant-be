from __future__ import annotations

from typing import Annotated, Any, Dict

from fastapi import APIRouter, Depends

from app.core.deps import require_role
from app.evaluation.runner import get_latest_results, run_evaluation
from app.models.user import User

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


@router.post("/run", response_model=Dict[str, Any])
async def run_evaluation_endpoint(
    current_user: Annotated[User, Depends(require_role(["admin"]))],
) -> Dict[str, Any]:
    """Chạy test đánh giá; chỉ dành cho Admin."""

    return run_evaluation()


@router.get("/results", response_model=Dict[str, Any])
async def get_evaluation_results(
    current_user: Annotated[User, Depends(require_role(["support", "approver", "admin"]))],
) -> Dict[str, Any]:
    """Trả về kết quả đánh giá mới nhất được lưu trữ trong bộ nhớ."""

    return get_latest_results()
