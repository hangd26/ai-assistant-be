from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.policy import Policy
from app.tools.base import (
    PermissionDeniedError,
    ToolBase,
    ToolValidationError,
    normalize_user_context,
)


class PolicyTool(ToolBase):
    """Đọc chính sách và nội dung các câu hỏi thường gặp để hỗ trợ và duyệt quy trình."""

    name = "read_policy"
    allowed_roles = {"sender", "support", "approver", "admin"}

    _FALLBACK_POLICIES: List[Dict[str, Any]] = [
        {
            "id": "policy-access",
            "category": "access",
            "title": "Tiếp cận yêu cầu truy cập",
            "content": "Tiếp cận yêu cầu truy cập phải được phê duyệt bởi quản lý trước khi được cấp.",
        },
        {
            "id": "policy-device",
            "category": "device",
            "title": "Yêu cầu thiết bị",
            "content": "Yêu cầu phần cứng cần có sự phê duyệt từ trung tâm chi phí và xác nhận tài sản.",
        },
        {
            "id": "policy-software",
            "category": "software",
            "title": "Chính sách hỗ trợ phần mềm",
            "content": "Các vé hỗ trợ cần bao gồm hệ thống bị ảnh hưởng và các bước tái tạo.",
        },
    ]

    def _query_policies(
        self,
        db: Session,
        *,
        category: Optional[str] = None,
        keyword: Optional[str] = None,
        policy_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = db.query(Policy)

        if policy_id:
            query = query.filter(Policy.id == policy_id)

        if category:
            query = query.filter(Policy.category.ilike(category))

        if keyword:
            kw = f"%{keyword}%"
            query = query.filter(
                or_(
                    Policy.title.ilike(kw),
                    Policy.content.ilike(kw),
                    Policy.category.ilike(kw),
                )
            )

        results = query.order_by(Policy.category, Policy.title).all()
        return [
            {
                "id": p.id,
                "category": p.category,
                "title": p.title,
                "content": p.content,
            }
            for p in results
        ]

    def read_policy(
        self,
        *,
        state: Dict[str, Any],
        category: Optional[str] = None,
        keyword: Optional[str] = None,
        policy_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        self.state = state
        self.user_role, self.user_id = normalize_user_context(
            state,
            user_role=self.user_role or state.get("current_user_role"),
            user_id=self.user_id or state.get("current_user_id"),
        )

        if not category and not keyword and not policy_id:
            raise ToolValidationError(
                "Ít nhất một trong category, keyword, hoặc policy_id phải được cung cấp."
            )

        self.ensure_allowed_role(self.allowed_roles)

        source = "database"
        policies: List[Dict[str, Any]] = []

        db: Optional[Session] = None
        try:
            db = SessionLocal()
            policies = self._query_policies(
                db,
                category=category,
                keyword=keyword,
                policy_id=policy_id,
            )
        except Exception:
           
            source = "fallback_mock"
            policies = self._fallback_filter(
                category=category, keyword=keyword, policy_id=policy_id
            )
        finally:
            if db is not None:
                db.close()

        if not policies and source == "database":
            source = "fallback_mock"
            policies = self._fallback_filter(
                category=category, keyword=keyword, policy_id=policy_id
            )

        result = {
            "source": source,
            "policies": policies,
            "count": len(policies),
            "requested_by": self.user_id,
            "filters": {
                "category": category,
                "keyword": keyword,
                "policy_id": policy_id,
            },
        }

        self.log_call(
            input_data={
                "category": category,
                "keyword": keyword,
                "policy_id": policy_id,
            },
            output=result,
        )
        return result

    def _fallback_filter(
        self,
        *,
        category: Optional[str] = None,
        keyword: Optional[str] = None,
        policy_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        filtered = self._FALLBACK_POLICIES[:]
        if policy_id:
            filtered = [p for p in filtered if p["id"] == policy_id]
        if category:
            filtered = [p for p in filtered if p["category"].lower() == category.lower()]
        if keyword:
            kw = keyword.lower()
            filtered = [
                p
                for p in filtered
                if kw in p["title"].lower() or kw in p["content"].lower()
            ]
        return filtered


def read_policy(
    state: Dict[str, Any],
    *,
    category: Optional[str] = None,
    keyword: Optional[str] = None,
    policy_id: Optional[str] = None,
    user_role: Optional[str] = None,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Đọc một chính sách hoặc câu hỏi thường gặp có kiểm tra ủy quyền."""

    final_role, final_user_id = normalize_user_context(
        state, user_role=user_role, user_id=user_id
    )
    tool = PolicyTool(state=state, user_role=final_role, user_id=final_user_id)
    return tool.read_policy(
        state=state,
        category=category,
        keyword=keyword,
        policy_id=policy_id,
    )
    
