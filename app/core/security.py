from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo 

from typing import Any, Dict, Mapping, Optional, Union

import bcrypt
from jose import JWTError, jwt

from app.core.config import get_settings
from app.models.ticket import Ticket
from app.models.user import User


def hash_password(password: str) -> str:
    """Hash mật khẩu sử dụng bcrypt."""
    if not password or not password.strip():
        raise ValueError("Yêu cầu nhập mật khẩu.")
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Xác minh mật khẩu rõ ràng so với hash bcrypt."""
    if not plain_password or not hashed_password:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8"),
        )
    except (ValueError, TypeError):
        return False


def create_access_token(
    subject: str,
    *,
    role: Optional[str] = None,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Tạo một token truy cập JWT được ký, mang theo chủ đề và vai trò tùy chọn."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    payload: Dict[str, Any] = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": expire,
    }
    if role:
        payload["role"] = role

    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> Dict[str, Any]:
    """Giải mã một JWT và trả về các claim của nó, hoặc raise JWTError nếu không hợp lệ."""
    settings = get_settings()
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise


def _extract_ticket_fields(ticket: Union[Ticket, Mapping[str, Any]]) -> tuple[Any, Any, Any]:
    """Helper lấy created_by, assigned_to, status từ Ticket hoặc dict."""
    if isinstance(ticket, Mapping):
        return (
            ticket.get("created_by"),
            ticket.get("assigned_to"),
            ticket.get("status"),
        )
    return ticket.created_by, ticket.assigned_to, ticket.status


def can_view_ticket(user: User, ticket: Union[Ticket, Mapping[str, Any]]) -> bool:
    """Áp dụng quy tắc hiển thị ticket, bao gồm lịch sử phê duyệt và thực thi cho approvers."""
    role = str(getattr(user, "role", "")).strip().lower()
    user_id = str(getattr(user, "id", ""))

    created_by, assigned_to, status = _extract_ticket_fields(ticket)

    if role == "admin":
        return True
    if role == "sender":
        return str(created_by) == user_id
    if role == "support":
        return True
    if role == "approver":
        return str(status) in {"PendingApproval", "Executed", "Rejected", "Closed"}
    return False


def can_approve_ticket(user: User, ticket: Union[Ticket, Mapping[str, Any]]) -> bool:
    """Yêu cầu vai trò Approver/Admin và cấm người tạo ticket phê duyệt ticket của họ."""
    role = str(getattr(user, "role", "")).strip().lower()
    if role not in {"approver", "admin"}:
        return False

    created_by, _, status = _extract_ticket_fields(ticket)

    if str(created_by) == str(getattr(user, "id", "")):
        return False
    return str(status) == "PendingApproval"


def calculate_payload_hash(payload: Mapping[str, Any]) -> str:
    """Tính toán một hash SHA-256 chuẩn cho sự toàn vẹn của payload phê duyệt."""
    encoded = json.dumps(
        dict(payload),
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_approval_payload(ticket: Ticket) -> Dict[str, Any]:
    """Build the canonical ticket payload reviewed by approvers."""
    return {
        "ticket_id": ticket.id,
        "title": ticket.title,
        "type": ticket.type,
        "priority": ticket.priority,
        "description": ticket.description,
    }


def compare_payload_hash(payload: Mapping[str, Any], approved_hash: str) -> bool:
    """Trả về True chỉ khi payload không thay đổi kể từ khi hash payload phê duyệt."""
    if not approved_hash:
        return False
    return hmac.compare_digest(calculate_payload_hash(payload), approved_hash)