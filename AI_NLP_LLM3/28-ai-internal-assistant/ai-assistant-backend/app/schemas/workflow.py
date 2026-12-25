from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from .ticket import TicketStatus


class WorkflowStateResponse(BaseModel):
    """Rà soát tình trạng một loạt các vé LangGraph hiện tại."""

    ticket_id: str
    status: TicketStatus
    priority: Optional[str] = None
    ticket_type: Optional[str] = None
    missing_fields: List[str] = Field(default_factory=list)
    planned_actions: List[Dict[str, Any]] = Field(default_factory=list)
    approval_status: Optional[str] = None
    approver_id: Optional[str] = None
    approved_payload_hash: Optional[str] = None
    idempotency_key: Optional[str] = None


class ResumeRequest(BaseModel):
    """Payload bên ngoài được sử dụng để tiếp tục một điểm kiểm tra workflow."""

    state_updates: Dict[str, Any] = Field(default_factory=dict)
    approval_status: Optional[str] = None
