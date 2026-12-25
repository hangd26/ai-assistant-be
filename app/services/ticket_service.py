from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from typing import Any, Dict, Iterable, List, Optional
from uuid import uuid4


_TICKET_STORE: Dict[str, Dict[str, Any]] = {}

HANOI_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

_ALLOWED_ROLES = {"sender", "support", "approver", "admin"}

_ALLOWED_STATUSES = {
    "New",
    "Triage",
    "NeedInfo",
    "Planned",
    "PendingApproval",
    "Executed",
    "Rejected",
    "Closed",
}

ALLOWED_TRANSITIONS: Dict[str, set[str]] = {
    "New": {"Triage"},
    "Triage": {"NeedInfo", "Planned"},
    "NeedInfo": {"Triage"},
    "Planned": {"PendingApproval"},
    "PendingApproval": {"Executed", "Rejected"},
    "Executed": {"Closed"},
    "Rejected": {"Closed"},
}


class TicketPermissionError(PermissionError):
    """Người dùng không được phép truy cập hoặc thay đổi ticket."""


class TicketNotFoundError(LookupError):
    """Ticket không tồn tại."""


class TicketService:
    """CRUD ticket + RBAC + kiểm soát chuyển trạng thái workflow."""

    def __init__(
        self,
        store: Optional[Dict[str, Dict[str, Any]]] = None,
        db: Optional[Any] = None,
    ) -> None:
        self.store = store if store is not None else _TICKET_STORE
        self.db = db

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _enum_value(value: Any, default: Optional[str] = None) -> Optional[str]:
        if value is None:
            return default
        return str(getattr(value, "value", value))

    @staticmethod
    def _normalize_create_payload(data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Khớp schema TicketCreate:
        - Ưu tiên input_query nếu có
        - type có thể None để LLM triage phân loại từ input_query
        - priority có thể None → dùng medium tạm trong bản ghi
        """
        input_query = (data.get("input_query") or "").strip()
        title = (data.get("title") or "").strip()
        description = (data.get("description") or "").strip()

        if input_query:
            if not title:
                title = input_query[:80]
            if not description:
                description = input_query

        if not title:
            raise ValueError("Cần ít nhất title hoặc input_query để tạo ticket.")
        if not description:
            description = title

        ticket_type = TicketService._enum_value(data.get("type"))
        priority = TicketService._enum_value(data.get("priority"), "medium")

        return {
            "title": title,
            "description": description,
            "type": ticket_type,
            "priority": priority or "medium",
            "input_query": input_query,
        }

    @staticmethod
    def _to_vietnam_time(value: datetime) -> datetime:
        """Normalize DB timestamps (SQLite may drop tzinfo) and expose Vietnam time."""
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(HANOI_TZ)

    @staticmethod
    def _serialize(ticket: Any) -> Dict[str, Any]:
        created_datetime = ticket.ticket_created_datetime or ticket.created_at
        created_datetime = TicketService._to_vietnam_time(created_datetime)
        return {
            "id": ticket.id,
            "title": ticket.title,
            "description": ticket.description,
            "type": ticket.type,
            "priority": ticket.priority,
            "status": ticket.status,
            "created_by": ticket.created_by,
            "assigned_to": ticket.assigned_to,
            "created_at": created_datetime,
            "ticket_created_datetime": created_datetime,
            "updated_at": ticket.updated_at,
        }

    @staticmethod
    def _serialize_memory_ticket(ticket: Dict[str, Any]) -> Dict[str, Any]:
        result = dict(ticket)
        created_datetime = result.get("ticket_created_datetime") or result.get("created_at")
        if created_datetime is not None:
            created_datetime = TicketService._to_vietnam_time(created_datetime)
            result["created_at"] = created_datetime
            result["ticket_created_datetime"] = created_datetime
        return result

    @staticmethod
    def _assert_transition(old_status: str, new_status: str) -> None:
        allowed = ALLOWED_TRANSITIONS.get(old_status, set())
        if new_status not in allowed:
            raise ValueError(
                f"Không được chuyển trạng thái {old_status} → {new_status}. "
                f"Cho phép: {sorted(allowed) or 'không có'}"
            )

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------

    def create_ticket(self, payload: Any, *, user_id: str, role: str) -> Dict[str, Any]:
        role = (role or "").strip().lower()
        if role not in _ALLOWED_ROLES:
            raise TicketPermissionError("Không biết hoặc không được phép.")

        if role not in {"sender", "support", "admin"}:
            raise TicketPermissionError("Role này không được tạo ticket.")

        data = payload.model_dump() if hasattr(payload, "model_dump") else dict(payload)
        normalized = self._normalize_create_payload(data)

        initial_status = "New"

        if self.db is not None:
            from app.models.ticket import Ticket

            ticket_id = str(uuid4())
            ticket = Ticket(
                id=ticket_id,
                title=normalized["title"],
                description=normalized["description"],
                type=normalized["type"],
                priority=normalized["priority"],
                status=initial_status,
                created_by=user_id,
                assigned_to=None,
                ticket_created_datetime=datetime.now(timezone.utc),
            )
            self.db.add(ticket)
            self.db.commit()
            self.db.refresh(ticket)
            result = self._serialize(ticket)
            
            result["input_query"] = normalized["input_query"]
            return result

        now = datetime.now(timezone.utc)
        ticket_id = str(uuid4())
        ticket = {
            "id": ticket_id,
            "title": normalized["title"],
            "description": normalized["description"],
            "type": normalized["type"],
            "priority": normalized["priority"],
            "status": initial_status,
            "created_by": user_id,
            "assigned_to": None,
            "created_at": now,
            "ticket_created_datetime": now,
            "updated_at": now,
            "input_query": normalized["input_query"],
        }
        self.store[ticket_id] = ticket
        return self._serialize_memory_ticket(ticket)

    # ------------------------------------------------------------------
    # RBAC view
    # ------------------------------------------------------------------

    def can_view_ticket(self, ticket: Dict[str, Any], *, user_id: str, role: str) -> bool:
        role = (role or "").strip().lower()
        if role == "admin":
            return True
        if role == "sender":
            return ticket.get("created_by") == user_id
        if role == "support":
            return True
        if role == "approver":
            return ticket.get("status") in {"PendingApproval", "Executed", "Rejected", "Closed"}
        return False

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def get_ticket(self, ticket_id: str, *, user_id: str, role: str) -> Dict[str, Any]:
        role = (role or "").strip().lower()

        if self.db is not None:
            from app.models.ticket import Ticket

            ticket = (
                self.db.query(Ticket)
                .filter(Ticket.id == ticket_id, Ticket.is_deleted.is_(False))
                .first()
            )
            if ticket is None:
                raise TicketNotFoundError(ticket_id)
            serialized = self._serialize(ticket)
            if not self.can_view_ticket(serialized, user_id=user_id, role=role):
                raise TicketPermissionError("User không được phép xem vé này.")
            return serialized

        ticket = self.store.get(ticket_id)
        if ticket is None or ticket.get("_is_deleted", False):
            raise TicketNotFoundError(ticket_id)
        if not self.can_view_ticket(ticket, user_id=user_id, role=role):
            raise TicketPermissionError("User không được phép xem vé này.")
        return self._serialize_memory_ticket(ticket)

    def list_tickets(
        self,
        *,
        user_id: str,
        role: str,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        assigned_to: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        role = (role or "").strip().lower()

        if self.db is not None:
            from app.models.ticket import Ticket

            query = self.db.query(Ticket).filter(Ticket.is_deleted.is_(False))
            if role == "sender":
                query = query.filter(Ticket.created_by == user_id)
            elif role == "approver":
                query = query.filter(Ticket.status.in_(
                    ["PendingApproval", "Executed", "Rejected", "Closed"]
                ))
            elif role not in {"support", "admin"}:
                return []

            if status:
                query = query.filter(Ticket.status == status)
            if priority:
                query = query.filter(Ticket.priority == priority)
            if assigned_to:
                query = query.filter(Ticket.assigned_to == assigned_to)

            return [
                self._serialize(t)
                for t in query.order_by(Ticket.created_at.desc()).all()
            ]

        items: Iterable[Dict[str, Any]] = self.store.values()
        filtered = [
            t for t in items
            if not t.get("_is_deleted", False)
            and self.can_view_ticket(t, user_id=user_id, role=role)
        ]
        if status:
            filtered = [t for t in filtered if t.get("status") == status]
        if priority:
            filtered = [t for t in filtered if t.get("priority") == priority]
        if assigned_to:
            filtered = [t for t in filtered if t.get("assigned_to") == assigned_to]
        return [self._serialize_memory_ticket(ticket) for ticket in filtered]

    def delete_ticket(self, ticket_id: str, *, user_id: str, role: str) -> None:
        """Soft-delete any active ticket, including executed tickets; admins only."""
        role = (role or "").strip().lower()
        if role != "admin":
            raise TicketPermissionError("Chỉ Admin mới được xóa ticket.")

        self.get_ticket(ticket_id, user_id=user_id, role=role)

        if self.db is not None:
            from app.models.ticket import Ticket

            ticket = (
                self.db.query(Ticket)
                .filter(Ticket.id == ticket_id, Ticket.is_deleted.is_(False))
                .first()
            )
            if ticket is None:
                raise TicketNotFoundError(ticket_id)
            ticket.is_deleted = True
            ticket.deleted_at = datetime.now(timezone.utc)
            ticket.updated_at = ticket.deleted_at
            self.db.commit()
            return

        ticket = self.store.get(ticket_id)
        if ticket is None or ticket.get("_is_deleted", False):
            raise TicketNotFoundError(ticket_id)
        ticket["_is_deleted"] = True
        ticket["deleted_at"] = datetime.now(timezone.utc)

    # ------------------------------------------------------------------
    # Status transition (có enforce matrix)
    # ------------------------------------------------------------------

    def update_ticket_status(
        self,
        ticket_id: str,
        new_status: str,
        *,
        user_id: str,
        role: str,
    ) -> Dict[str, Any]:
        role = (role or "").strip().lower()
        if role not in {"support", "approver", "admin"}:
            raise TicketPermissionError("Chỉ các luồng vận hành chính mới có thể thay đổi trạng thái vé.")
        if new_status not in _ALLOWED_STATUSES:
            raise ValueError(f"Trạng thái workflow không hợp lệ: {new_status}")

        if self.db is not None:
            from app.models.ticket import Ticket

            ticket = (
                self.db.query(Ticket)
                .filter(Ticket.id == ticket_id, Ticket.is_deleted.is_(False))
                .first()
            )
            if ticket is None:
                raise TicketNotFoundError(ticket_id)

            serialized = self._serialize(ticket)
            if not self.can_view_ticket(serialized, user_id=user_id, role=role):
                raise TicketPermissionError("User không được phép cập nhật vé này.")

            self._assert_transition(ticket.status, new_status)
            ticket.status = new_status
            ticket.updated_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(ticket)
            return self._serialize(ticket)

        ticket = self.store.get(ticket_id)
        if ticket is None or ticket.get("_is_deleted", False):
            raise TicketNotFoundError(ticket_id)
        if not self.can_view_ticket(ticket, user_id=user_id, role=role):
            raise TicketPermissionError("User không được phép cập nhật vé này.")

        old_status = ticket["status"]
        self._assert_transition(old_status, new_status)
        ticket["status"] = new_status
        ticket["updated_at"] = datetime.now(timezone.utc)
        ticket["_status_transition"] = {"from": old_status, "to": new_status}
        return dict(ticket)


# ------------------------------------------------------------------
# Module-level helpers 
# ------------------------------------------------------------------

def create_ticket(payload: Any, *, user_id: str, role: str) -> Dict[str, Any]:
    return TicketService().create_ticket(payload, user_id=user_id, role=role)


def get_ticket(ticket_id: str, *, user_id: str, role: str) -> Dict[str, Any]:
    return TicketService().get_ticket(ticket_id, user_id=user_id, role=role)


def list_tickets(
    *,
    user_id: str,
    role: str,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    assigned_to: Optional[str] = None,
) -> List[Dict[str, Any]]:
    return TicketService().list_tickets(
        user_id=user_id,
        role=role,
        status=status,
        priority=priority,
        assigned_to=assigned_to,
    )


def update_ticket_status(
    ticket_id: str,
    new_status: str,
    *,
    user_id: str,
    role: str,
) -> Dict[str, Any]:
    return TicketService().update_ticket_status(
        ticket_id, new_status, user_id=user_id, role=role
    )