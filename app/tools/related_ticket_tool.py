from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.ticket import Ticket
from app.tools.base import (
    ToolBase,
    ToolValidationError,
    normalize_user_context,
)


class RelatedTicketTool(ToolBase):
    """Tìm các ticket liên quan hoặc trùng lặp để hỗ trợ triage."""

    name = "find_related_tickets"
    allowed_roles = {"support", "admin"}

    _FALLBACK_TICKETS: List[Dict[str, Any]] = [
        {
            "id": "T-1001",
            "title": "VPN access expired",
            "description": "Truy cập VPN đã hết hạn và người dùng không thể kết nối.",
            "status": "PendingApproval",
            "priority": "high",
            "type": "access_request",
        },
        {
            "id": "T-1002",
            "title": "Requested new laptop for developer",
            "description": "Developer cần laptop do sự cố phần cứng.",
            "status": "Closed",
            "priority": "medium",
            "type": "device_request",
        },
        {
            "id": "T-1003",
            "title": "Cannot access internal tools",
            "description": "User không thể truy cập Jira và Confluence.",
            "status": "NeedInfo",
            "priority": "high",
            "type": "access_request",
        },
    ]

    def _to_dict(self, ticket: Ticket) -> Dict[str, Any]:
        return {
            "id": ticket.id,
            "title": ticket.title,
            "description": (ticket.description or "")[:300],  
            "status": ticket.status,
            "priority": ticket.priority,
            "type": ticket.type,
            "created_by": ticket.created_by,
            "assigned_to": ticket.assigned_to,
        }

    def _query_related(
        self,
        db: Session,
        *,
        ticket_id: Optional[str] = None,
        keyword: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = db.query(Ticket).filter(Ticket.is_deleted.is_(False))

        
        current_type: Optional[str] = None
        if ticket_id:
            current = (
                db.query(Ticket)
                .filter(Ticket.id == ticket_id, Ticket.is_deleted.is_(False))
                .first()
            )
            if current:
                current_type = current.type
            query = query.filter(Ticket.id != ticket_id)

        conditions = []

        if keyword:
            kw = f"%{keyword}%"
            conditions.append(
                or_(
                    Ticket.title.ilike(kw),
                    Ticket.description.ilike(kw),
                )
            )

        if current_type:
            conditions.append(Ticket.type == current_type)

        if conditions:
            
            from sqlalchemy import or_ as sql_or
            query = query.filter(sql_or(*conditions)) if len(conditions) > 1 else query.filter(conditions[0])

        results = query.order_by(Ticket.updated_at.desc()).limit(20).all()

        return [self._to_dict(t) for t in results]

    def find_related_tickets(
        self,
        *,
        state: Dict[str, Any],
        ticket_id: Optional[str] = None,
        keyword: Optional[str] = None,
    ) -> Dict[str, Any]:
        self.state = state
        self.user_role, self.user_id = normalize_user_context(
            state,
            user_role=self.user_role or state.get("current_user_role"),
            user_id=self.user_id or state.get("current_user_id"),
        )

        if not ticket_id and not keyword:
            raise ToolValidationError("Hoặc ticket_id hoặc yêu cầu từ khoá.")

        self.ensure_allowed_role(self.allowed_roles)

        source = "database"
        related: List[Dict[str, Any]] = []

        db: Optional[Session] = None
        try:
            db = SessionLocal()
            related = self._query_related(db, ticket_id=ticket_id, keyword=keyword)
        except Exception:
            source = "fallback_mock"
            related = self._fallback_filter(ticket_id=ticket_id, keyword=keyword)
        finally:
            if db is not None:
                db.close()

        if not related and source == "database":
            source = "fallback_mock"
            related = self._fallback_filter(ticket_id=ticket_id, keyword=keyword)

        result = {
            "source": source,
            "related_tickets": related,
            "count": len(related),
            "ticket_id": ticket_id,
            "keyword": keyword,
        }

        self.log_call(
            input_data={"ticket_id": ticket_id, "keyword": keyword},
            output=result,
        )
        return result

    def _fallback_filter(
        self,
        *,
        ticket_id: Optional[str] = None,
        keyword: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        filtered = self._FALLBACK_TICKETS[:]
        if ticket_id:
            filtered = [t for t in filtered if t["id"] == ticket_id]
        if keyword:
            kw = keyword.lower()
            filtered = [
                t
                for t in filtered
                if kw in t["title"].lower()
                or kw in t.get("description", "").lower()
                or kw in t["status"].lower()
            ]
        return filtered


def find_related_tickets(
    state: Dict[str, Any],
    *,
    ticket_id: Optional[str] = None,
    keyword: Optional[str] = None,
    user_role: Optional[str] = None,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Tìm các ticket liên quan hoặc trùng lặp để hỗ trợ triage và xem xét."""

    final_role, final_user_id = normalize_user_context(
        state, user_role=user_role, user_id=user_id
    )
    tool = RelatedTicketTool(state=state, user_role=final_role, user_id=final_user_id)
    return tool.find_related_tickets(
        state=state, ticket_id=ticket_id, keyword=keyword
    )