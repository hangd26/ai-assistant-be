from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.ticket import Ticket


def list_pending_approvals(
    state: Dict[str, Any] | None = None,
    *,
    approver_role: Optional[str] = None,
    limit: int = 50,
) -> Dict[str, Any]:
    """
    Liệt kê các ticket đang ở trạng thái PendingApproval.

    Args:
        state: TicketState (có thể chứa current_user_role, current_user_id).
        approver_role: Nếu truyền, chỉ trả ticket phù hợp role (mở rộng sau).
        limit: Số lượng tối đa.

    Returns:
        {
            "success": True/False,
            "count": int,
            "tickets": [
                {
                    "ticket_id": str,
                    "title": str,
                    "ticket_type": str,
                    "priority": str,
                    "status": str,
                    "created_by": str,
                    "created_at": str | None,
                },
                ...
            ]
        }
    """
    db: Session = SessionLocal()
    try:
        query = (
            db.query(Ticket)
            .filter(Ticket.status == "PendingApproval")
            .filter(Ticket.is_deleted == False)  # noqa: E712
            .order_by(Ticket.ticket_created_datetime.desc())
            .limit(limit)
        )

        # Có thể mở rộng filter theo role / department sau
        # if approver_role:
        #     query = query.filter(...)

        rows = query.all()

        tickets: List[Dict[str, Any]] = []
        for t in rows:
            tickets.append({
                "ticket_id": t.id,
                "title": t.title,
                "ticket_type": t.type,
                "priority": t.priority,
                "status": t.status,
                "created_by": t.created_by,
                "assigned_to": t.assigned_to,
                "created_at": (
                    t.ticket_created_datetime.isoformat()
                    if t.ticket_created_datetime
                    else None
                ),
            })

        return {
            "success": True,
            "count": len(tickets),
            "tickets": tickets,
        }
    except Exception as exc:
        return {
            "success": False,
            "count": 0,
            "tickets": [],
            "error": str(exc),
        }
    finally:
        db.close()