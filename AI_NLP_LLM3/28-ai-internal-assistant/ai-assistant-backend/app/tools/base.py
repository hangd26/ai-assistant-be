from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Iterable, Mapping, Optional, Sequence

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.graph.state import TicketState


class ToolValidationError(ValueError):
    """Đưa ra lỗi khi payload đầu vào của công cụ không hợp lệ."""


class PermissionDeniedError(PermissionError):
    """Đưa ra lỗi khi người dùng hiện tại không có quyền gọi một công cụ."""


class ToolBase:
    """Các logic chung cho việc xác minh đầu vào, ủy quyền, và ghi nhật ký gọi."""

    name: str
    allowed_roles: set[str]

    def __init__(
        self,
        state: Optional[TicketState] = None,
        *,
        user_role: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> None:
        self.state = state or {}
        self.user_role = (user_role or str(self.state.get("current_user_role") or "")).strip()
        self.user_id = (user_id or str(self.state.get("current_user_id") or "")).strip()

    def ensure_state(self) -> TicketState:
        if not isinstance(self.state, dict):
            raise ToolValidationError("Tình trạng Tool phải là một dictionary-like TicketState.")
        return self.state

    def validate_required_fields(
        self,
        payload: Mapping[str, Any],
        required_fields: Sequence[str],
    ) -> None:
        missing: list[str] = []
        for field_name in required_fields:
            value = payload.get(field_name)
            if value is None or (isinstance(value, str) and not value.strip()):
                missing.append(field_name)
        if missing:
            raise ToolValidationError(f"Thiếu các trường bắt buộc: {', '.join(missing)}")

    def ensure_allowed_role(self, allowed_roles: Optional[Iterable[str]] = None) -> str:
        roles = {r.strip().lower() for r in (allowed_roles or self.allowed_roles or []) if r}
        if not roles:
            return self.user_role

        normalized = (self.user_role or "").strip().lower()
        if normalized not in roles:
            raise PermissionDeniedError(
                f"User role '{normalized or 'unknown'}' is not allowed to call {self.name}. "
                f"Allowed roles: {sorted(roles)}"
            )
        return normalized

    def get_state_value(self, key: str, default: Any = None) -> Any:
        return self.ensure_state().get(key, default)

    def get_db(self) -> Session:
        """Trả về một SQLAlchemy session mới. Caller phải tự đóng session."""
        return SessionLocal()

    def log_call(
        self,
        *,
        input_data: Mapping[str, Any],
        output: Any,
        success: bool = True,
        extra: Optional[Mapping[str, Any]] = None,
    ) -> None:
        state = self.ensure_state()
        history: list[dict[str, Any]] = state.setdefault("tool_call_history", [])
        history.append(
            {
                "tool": self.name,
                "user_id": self.user_id,
                "user_role": self.user_role,
                "input": dict(input_data),
                "output": output,
                "success": success,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                **({"extra": dict(extra)} if extra else {}),
            }
        )


def normalize_user_context(
    state: Optional[TicketState],
    *,
    user_role: Optional[str] = None,
    user_id: Optional[str] = None,
) -> tuple[str, str]:
    resolved_state = state or {}
    resolved_role = (user_role or resolved_state.get("current_user_role") or "").strip()
    resolved_user_id = (user_id or resolved_state.get("current_user_id") or "").strip()
    return resolved_role, resolved_user_id
