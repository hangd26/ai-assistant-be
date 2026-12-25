from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any, Dict, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.log import IdempotencyKey, ToolCallLog
from app.tools.base import (
    PermissionDeniedError,
    ToolBase,
    ToolValidationError,
    normalize_user_context,
)


class ExecuteTool(ToolBase):
    """Thực thi một hành động được phê duyệt với bảo vệ idempotency (DB-backed)."""

    name = "execute_simulated_action"
    allowed_roles = {"support", "approver", "admin"}

    def _compute_payload_hash(self, payload: Dict[str, Any]) -> str:
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()

    def _persist_tool_log(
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

    def execute_simulated_action(
        self,
        *,
        state: Dict[str, Any],
        ticket_id: str,
        action: str,
        idempotency_key: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        self.state = state
        self.user_role, self.user_id = normalize_user_context(
            state,
            user_role=self.user_role or state.get("current_user_role"),
            user_id=self.user_id or state.get("current_user_id"),
        )

        if not ticket_id or not str(ticket_id).strip():
            raise ToolValidationError("Yêu cầu ticket_id.")
        if not action or not str(action).strip():
            raise ToolValidationError("Yêu cầu hành động.")
        if not idempotency_key or not str(idempotency_key).strip():
            raise ToolValidationError("Yêu cầu idempotency_key.")

        approval_status = str(state.get("approval_status") or "").lower()
        if approval_status != "approved":
            raise PermissionDeniedError(
                "Thực thi hành động chỉ được phép sau khi ticket đã được phê duyệt."
            )

        payload = payload or {}

        approved_hash = state.get("approved_payload_hash")
        if approved_hash:
            candidate_hash = self._compute_payload_hash(payload)
            if candidate_hash != approved_hash:
                raise ToolValidationError("Payload không khớp với hash đã phê duyệt.")

        input_data = {
            "ticket_id": ticket_id,
            "action": action,
            "idempotency_key": idempotency_key,
            "payload": payload,
        }

        db: Optional[Session] = None
        try:
            db = SessionLocal()

            existing = (
                db.query(IdempotencyKey)
                .filter(IdempotencyKey.key == idempotency_key)
                .first()
            )

            if existing:
                
                if existing.ticket_id != ticket_id or existing.action != action:
                    raise ToolValidationError(
                        "Idempotency key đã được dùng cho ticket/action khác."
                    )

                duplicate_result = {
                    "status": "duplicate",
                    "message": "Thực thi đã được ghi lại cho key idempotency này.",
                    "previous_result": existing.result,
                    "executed_at": existing.executed_at.isoformat()
                    if existing.executed_at
                    else None,
                }

                self.log_call(input_data=input_data, output=duplicate_result)
                return duplicate_result

            result = {
                "status": "success",
                "ticket_id": ticket_id,
                "action": action,
                "idempotency_key": idempotency_key,
                "result": {
                    "kind": "simulated",
                    "outcome": "approved_action_completed",
                    "details": f"Action '{action}' executed for ticket {ticket_id}.",
                },
            }

            idem_record = IdempotencyKey(
                key=idempotency_key,
                ticket_id=ticket_id,
                action=action,
                result=result,
            )
            db.add(idem_record)

            self._persist_tool_log(db, ticket_id=ticket_id, input_data=input_data, output=result)

            try:
                db.commit()
            except IntegrityError:
                db.rollback()
            
                existing = (
                    db.query(IdempotencyKey)
                    .filter(IdempotencyKey.key == idempotency_key)
                    .first()
                )
                if existing:
                    return {
                        "status": "duplicate",
                        "message": "Thực thi đã được ghi lại cho key idempotency này (race).",
                        "previous_result": existing.result,
                    }
                raise

            self.log_call(input_data=input_data, output=result)
            return result

        finally:
            if db is not None:
                db.close()


def execute_simulated_action(
    state: Dict[str, Any],
    *,
    ticket_id: str,
    action: str,
    idempotency_key: str,
    payload: Optional[Dict[str, Any]] = None,
    user_role: Optional[str] = None,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Thực thi một hành động được phê duyệt với idempotency bền vững."""

    final_role, final_user_id = normalize_user_context(
        state, user_role=user_role, user_id=user_id
    )
    tool = ExecuteTool(state=state, user_role=final_role, user_id=final_user_id)
    return tool.execute_simulated_action(
        state=state,
        ticket_id=ticket_id,
        action=action,
        idempotency_key=idempotency_key,
        payload=payload,
    )