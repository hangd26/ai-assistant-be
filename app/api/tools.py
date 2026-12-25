from __future__ import annotations

from typing import Annotated, Any, Dict, List

from fastapi import APIRouter, Depends

from app.core.deps import require_role
from app.models.user import User

router = APIRouter(prefix="/tools", tags=["tools"])


@router.get("", response_model=List[Dict[str, Any]])
async def list_tools(
    current_user: Annotated[
        User,
        Depends(require_role(["sender", "support", "approver", "admin"])),
    ],
) -> List[Dict[str, Any]]:
    """Đưa ra danh sách các công cụ, mô tả, quyền vai trò và cấu trúc tham số."""

    return [
        {
            "name": "read_policy",
            "description": "Đọc chính sách hoặc nội dung các câu hỏi thường gặp.",
            "allowed_roles": ["support", "approver", "admin"],
            "parameters": {
                "category": "string",
                "keyword": "string",
                "policy_id": "string",
            },
        },
        {
            "name": "lookup_asset_permission",
            "description": "Xem chi tiết quyền hạn được phép.",
            "allowed_roles": ["support", "approver", "admin"],
            "parameters": {
                "asset_id": "string",
                "asset_name": "string",
                "user_id": "string",
            },
        },
        {
            "name": "find_related_tickets",
            "description": "Tìm vé trùng lặp hoặc liên quan.",
            "allowed_roles": ["support", "admin"],
            "parameters": {
                "ticket_id": "string",
                "keyword": "string",
            },
        },
        {
            "name": "draft_action",
            "description": "Soạn thảo hành động hoặc kế hoạch phân công.",
            "allowed_roles": ["support", "approver", "admin"],
            "parameters": {
                "ticket_id": "string",
                "actions": "array",
                "assignee": "string",
            },
        },
        {
            "name": "execute_simulated_action",
            "description": "Thực thi một hành động đã được phê duyệt.",
            "allowed_roles": ["support", "approver", "admin"],
            "parameters": {
                "ticket_id": "string",
                "action": "string",
                "idempotency_key": "string",
                "payload": "object",
            },
        },
    ]
