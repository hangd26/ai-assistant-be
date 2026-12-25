from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.log import ToolCallLog
from app.models.ticket import Ticket
from app.tools.base import (
    ToolBase,
    ToolValidationError,
    normalize_user_context,
)


class DraftTool(ToolBase):
    """Dự thảo kế hoạch hành động hoặc phân công trước khi phê duyệt."""

    name = "draft_action"
    allowed_roles = {"support", "approver", "admin"}

    def _default_actions(self, ticket_type: Optional[str], assignee: Optional[str]) -> List[Dict[str, Any]]:
        """Sinh default actions phù hợp với loại ticket."""
        owner = assignee or self.user_id or "support"
        base = [
            {"step": 1, "action": "Review related policy", "owner": owner},
            {"step": 2, "action": "Validate asset / access / request details", "owner": owner},
        ]

        t = (ticket_type or "").lower()
        if "device" in t or "laptop" in t or "hardware" in t:
            base.append({"step": 3, "action": "Kiểm tra tồn kho tài sản và giao thiết bị", "owner": owner})
        elif "access" in t or "permission" in t or "vpn" in t:
            base.append({"step": 3, "action": "Xác định lại vai trò của người yêu cầu và cấp quyền truy cập", "owner": owner})
        elif "software" in t or "support" in t:
            base.append({"step": 3, "action": "Tái hiện vấn đề và đề xuất giải pháp", "owner": owner})
        else:
            base.append({"step": 3, "action": "Chuẩn bị kế hoạch hành động cuối cùng để phê duyệt", "owner": owner})

        return base

    def _persist_audit(
        self,
        db: Session,
        *,
        ticket_id: str,
        input_data: Dict[str, Any],
        output: Dict[str, Any],
    ) -> None:
        log = ToolCallLog(
            id=str(uuid.uuid4()),
            ticket_id=ticket_id,
            tool_name=self.name,
            input=input_data,
            output=output,
            user_id=self.user_id or "system",
        )
        db.add(log)
        db.commit()

    def draft_action(
        self,
        *,
        state: Dict[str, Any],
        ticket_id: str,
        actions: Optional[List[Dict[str, Any]]] = None,
        assignee: Optional[str] = None,
    ) -> Dict[str, Any]:
        self.state = state
        self.user_role, self.user_id = normalize_user_context(
            state,
            user_role=self.user_role or state.get("current_user_role"),
            user_id=self.user_id or state.get("current_user_id"),
        )

        if not ticket_id or not str(ticket_id).strip():
            raise ToolValidationError("ticket_id is required.")

        self.ensure_allowed_role(self.allowed_roles)

        ticket_type: Optional[str] = None
        source = "generated"

        db: Optional[Session] = None
        try:
            db = SessionLocal()
            ticket = (
                db.query(Ticket)
                .filter(Ticket.id == ticket_id, Ticket.is_deleted.is_(False))
                .first()
            )
            if not ticket:
                raise ToolValidationError(f"Ticket '{ticket_id}' không tồn tại.")

            ticket_type = ticket.type
            source = "database_enriched"

            # Nếu caller không truyền actions thì sinh default dựa trên type
            final_actions = actions if actions is not None else self._default_actions(ticket_type, assignee)

            draft = {
                "ticket_id": ticket_id,
                "assignee": assignee,
                "actions": final_actions,
                "status": "draft",
                "ticket_type": ticket_type,
                "ticket_title": ticket.title,
                "ticket_priority": ticket.priority,
            }

            result = {
                "source": source,
                "draft": draft,
            }

            input_data = {
                "ticket_id": ticket_id,
                "assignee": assignee,
                "actions": actions,
            }

            self._persist_audit(db, ticket_id=ticket_id, input_data=input_data, output=result)

            self.log_call(input_data=input_data, output=result)
            return result

        finally:
            if db is not None:
                db.close()


def draft_action(
    state: Dict[str, Any],
    *,
    ticket_id: str,
    actions: Optional[List[Dict[str, Any]]] = None,
    assignee: Optional[str] = None,
    user_role: Optional[str] = None,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Tạo một kế hoạch hành động dự thảo cho một ticket."""

    final_role, final_user_id = normalize_user_context(
        state, user_role=user_role, user_id=user_id
    )
    tool = DraftTool(state=state, user_role=final_role, user_id=final_user_id)
    return tool.draft_action(
        state=state,
        ticket_id=ticket_id,
        actions=actions,
        assignee=assignee,
    )
