from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from threading import Lock
from typing import Any, Callable, Dict, Optional, Tuple


_IDEMPOTENCY_STORE: Dict[str, Dict[str, Any]] = {}
_LOCK = Lock()


class IdempotencyConflictError(RuntimeError):
    """Lỗi sẽ xuất hiện khi một key tồn tại cho vé hoặc hành động khác."""


class IdempotencyService:
    """Ngưỡng an toàn được đảm bảo bởi qua việc đăng ký cho các hành động mô phỏng và thực tế."""

    def __init__(self, store: Optional[Dict[str, Dict[str, Any]]] = None) -> None:
        self.store = store if store is not None else _IDEMPOTENCY_STORE

    def check_and_set_idempotency_key(
        self,
        key: str,
        *,
        ticket_id: str,
        action: str,
        result: Dict[str, Any],
    ) -> Tuple[bool, Dict[str, Any]]:
        """Kiểm tra và tạo một từ khoá hay key nếu việc thực thi được thực hiện ngay."""

        if not key or not key.strip():
            raise ValueError("idempotency_key is required.")

        with _LOCK:
            existing = self.store.get(key)
            if existing:
                if existing["ticket_id"] != ticket_id or existing["action"] != action:
                    raise IdempotencyConflictError("Idempotency key thuộc về các hành động khác.")
                return False, existing["result"]

            record = {
                "key": key,
                "ticket_id": ticket_id,
                "action": action,
                "executed_at": datetime.now(timezone.utc),
                "result": dict(result),
            }
            self.store[key] = record
            # TODO: persist IdempotencyKey to SQLAlchemy/PostgreSQL atomically.
            return True, dict(result)

    def execute_safely(
        self,
        key: str,
        *,
        ticket_id: str,
        action: str,
        executor: Callable[[], Dict[str, Any]],
    ) -> Tuple[bool, Dict[str, Any]]:
        """Chỉ thực thi một lần, trả về kết quả hiện tại khi thử lại."""

        if not key or not key.strip():
            raise ValueError("idempotency_key is required.")

        with _LOCK:
            existing = self.store.get(key)
            if existing:
                if existing["ticket_id"] != ticket_id or existing["action"] != action:
                    raise IdempotencyConflictError("Idempotency key thuộc về các hành động khác.")
                return False, existing["result"]

            result = executor()
            record = {
                "key": key,
                "ticket_id": ticket_id,
                "action": action,
                "executed_at": datetime.now(timezone.utc),
                "result": dict(result),
            }
            self.store[key] = record
            # TODO: persist atomically in PostgreSQL; DB unique constraint should be authoritative.
            return True, dict(result)


def check_and_set_idempotency_key(key: str, *, ticket_id: str, action: str, result: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
    return IdempotencyService().check_and_set_idempotency_key(key, ticket_id=ticket_id, action=action, result=result)


def execute_safely(key: str, *, ticket_id: str, action: str, executor: Callable[[], Dict[str, Any]]) -> Tuple[bool, Dict[str, Any]]:
    return IdempotencyService().execute_safely(key, ticket_id=ticket_id, action=action, executor=executor)
