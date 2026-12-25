from __future__ import annotations

import hashlib
import hmac
import json

from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import uuid4

from sqlalchemy.orm import Session
from app.models.approval import Approval


class ApprovalPermissionError(PermissionError):
    """Xảy ra lỗi cấp quyền sai vai trò hoặc vi phạm cấp quyền cho chính mình trong anti-self-approval."""

class ApprovalNotFoundError(LookupError):
    """Xảy ra lỗi khi không tìm thấy yêu cầu phê duyệt."""


class ApprovalPayloadChangedError(ValueError):
    """Xảy ra lỗi khi payload phê duyệt không còn khớp với hash đã lưu."""


class ApprovalAlreadyDecidedError(ValueError):
    """Yêu cầu phê duyệt đã được xử lý trước đó."""

def calculate_payload_hash(payload: Dict[str, Any]) -> str:
    """Tính toán một hash SHA-256 ổn định cho một payload phê duyệt."""

    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


class ApprovalService:
    """Duyệt yêu cầu với SQLAlchemy trong ứng dụng và in-memory store trong unit tests."""

    def __init__(
        self,
        db: Optional[Session] = None,
        store: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> None:
        self.db = db
        self.store = store if store is not None else {}

    def create_approval_request(
        self,
        *,
        ticket_id: str,
        created_by_id: str,
        payload: Dict[str, Any],
        approver_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Tạo một yêu cầu phê duyệt và hash payload đã được phê duyệt."""

        approval_id = str(uuid4())
        payload_hash = calculate_payload_hash(payload)

        if self.db is None:
            record = {
                "id": approval_id,
                "ticket_id": ticket_id,
                "approver_id": approver_id,
                "payload_hash": payload_hash,
                "decision": "pending",
                "decided_at": None,
                "notes": None,
                "payload": dict(payload),
                "created_by_id": created_by_id,
            }
            self.store[approval_id] = record
            return dict(record)

        if approver_id is None:
            from app.models.user import User

            assigned_approver = (
                self.db.query(User).filter(User.role == "approver").first()
                or self.db.query(User).filter(User.role == "admin").first()
            )
            if assigned_approver is None:
                raise ValueError("Không tìm thấy tài khoản approver hoặc admin.")
            approver_id = assigned_approver.id

        approval = Approval(
            id=approval_id,
            ticket_id=ticket_id,
            approver_id=approver_id,
            payload_hash=payload_hash,
            decision="pending",
            notes=None,
        )
        self.db.add(approval)
        self.db.commit()
        self.db.refresh(approval)

        return {
            "id": approval.id,
            "ticket_id": approval.ticket_id,
            "approver_id": approval.approver_id,
            "payload_hash": approval.payload_hash,
            "decision": approval.decision,
            "decided_at": approval.decided_at,
            "notes": approval.notes,
            "payload": dict(payload),
            "created_by_id": created_by_id,
        }

    def decide_approval(
        self,
        approval_id: str,
        decision: str,
        *,
        approver_id: str,
        approver_role: str,
        payload: Dict[str, Any],
        notes: Optional[str] = None,
        created_by_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Quyết định approval sau khi kiểm tra RBAC, self-approval và payload."""

        approval: Any
        if self.db is not None:
            approval = self.db.query(Approval).filter(Approval.id == approval_id).first()
        else:
            approval = self.store.get(approval_id)
        if approval is None:
            raise ApprovalNotFoundError(approval_id)

        if (approver_role or "").strip().lower() not in {"approver", "admin"}:
            raise ApprovalPermissionError("Chỉ có Approver hoặc Admin mới có thể quyết định phê duyệt.")

        creator_id = created_by_id or (
            approval.get("created_by_id") if isinstance(approval, dict) else None
        )
        if creator_id and approver_id == creator_id:
            raise ApprovalPermissionError("Người tạo vé không thể phê duyệt vé của họ.")

        current_decision = approval.get("decision") if isinstance(approval, dict) else approval.decision
        if current_decision != "pending":
            raise ApprovalAlreadyDecidedError("Yêu cầu phê duyệt đã được xử lý.")

        stored_hash = approval.get("payload_hash") if isinstance(approval, dict) else approval.payload_hash
        incoming_hash = calculate_payload_hash(payload)
        if not hmac.compare_digest(incoming_hash, stored_hash):
            raise ApprovalPayloadChangedError(
                "Payload thay đổi sau khi yêu cầu phê duyệt; cần phê duyệt lại."
            )

        normalized = (
            "approved"
            if decision.lower() in {"approve", "approved"}
            else "rejected"
            if decision.lower() in {"reject", "rejected"}
            else ""
        )
        if not normalized:
            raise ValueError("Quyết định phải là approved hoặc rejected.")

        decided_at = datetime.now(timezone.utc)
        if isinstance(approval, dict):
            approval.update({
                "approver_id": approver_id,
                "decision": normalized,
                "decided_at": decided_at,
                "notes": notes,
            })
        else:
            approval.approver_id = approver_id
            approval.decision = normalized
            approval.decided_at = decided_at
            approval.notes = notes
            self.db.commit()
            self.db.refresh(approval)

        return {
            "id": approval.get("id") if isinstance(approval, dict) else approval.id,
            "ticket_id": approval.get("ticket_id") if isinstance(approval, dict) else approval.ticket_id,
            "approver_id": approval.get("approver_id") if isinstance(approval, dict) else approval.approver_id,
            "payload_hash": approval.get("payload_hash") if isinstance(approval, dict) else approval.payload_hash,
            "decision": approval.get("decision") if isinstance(approval, dict) else approval.decision,
            "decided_at": approval.get("decided_at") if isinstance(approval, dict) else approval.decided_at,
            "notes": approval.get("notes") if isinstance(approval, dict) else approval.notes,
        }


def create_approval_request(
    db: Session,
    *,
    ticket_id: str,
    created_by_id: str,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    return ApprovalService(db).create_approval_request(
        ticket_id=ticket_id,
        created_by_id=created_by_id,
        payload=payload,
    )


def decide_approval(
    db: Session,
    approval_id: str,
    decision: str,
    *,
    approver_id: str,
    approver_role: str,
    payload: Dict[str, Any],
    notes: Optional[str] = None,
    created_by_id: Optional[str] = None,
) -> Dict[str, Any]:
    return ApprovalService(db).decide_approval(
        approval_id,
        decision,
        approver_id=approver_id,
        approver_role=approver_role,
        payload=payload,
        notes=notes,
        created_by_id=created_by_id,
    )

