from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Literal, Optional

from pydantic import BaseModel, Field


class ApprovalDecision(BaseModel):
    """Quyết định của người phê duyệt; hash payload bảo vệ chống lại việc thay đổi phê duyệt."""

    decision: Literal["approve", "reject", "rejected"]
    payload_hash: str = Field(min_length=64, max_length=64)
    notes: Optional[str] = None


class ApprovalResponse(BaseModel):
    """Bản ghi hoặc phản hồi yêu cầu phê duyệt."""

    id: str
    ticket_id: str
    approver_id: Optional[str] = None
    payload_hash: str
    decision: Literal["pending", "approved", "rejected"]
    decided_at: Optional[datetime] = None
    notes: Optional[str] = None
    payload: Dict[str, Any] = Field(default_factory=dict)
