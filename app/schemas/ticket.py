from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field, model_validator

HANOI_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

class TicketType(str, Enum):
    software_support = "software_support"
    device_request = "device_request"
    access_request = "access_request"


class TicketPriority(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"
    urgent = "urgent"


class TicketStatus(str, Enum):
    New = "New"
    Triage = "Triage"
    NeedInfo = "NeedInfo"
    Planned = "Planned"
    PendingApproval = "PendingApproval"
    Executed = "Executed"
    Rejected = "Rejected"
    Closed = "Closed"



class UserRole(str, Enum):
    SENDER = "sender"
    SUPPORT = "support"
    APPROVER = "approver"
    ADMIN = "admin"


class TicketCreate(BaseModel):
    """Payload tạo ticket; creation time is assigned by the server, never by the client."""

    title: Optional[str] = Field(default=None, min_length=3, max_length=255)
    description: Optional[str] = Field(default=None, min_length=5)
    input_query: Optional[str] = Field(
        default=None,
        min_length=5,
        description="Câu hỏi / mô tả tự nhiên từ nhân viên (Sender)",
        examples=["Tôi cần cấp MacBook Pro 14 cho nhân viên mới phòng Dev"],
    )
    type: Optional[TicketType] = Field(
        default=None,
        description="Optional. Nếu bỏ trống, LLM triage sẽ phân loại.",
    )
    priority: Optional[TicketPriority] = Field(
        default=None,
        description="Optional. Nếu bỏ trống, LLM triage sẽ đề xuất.",
    )

    @model_validator(mode="after")
    def require_query_or_title(self) -> "TicketCreate":
        has_query = bool(self.input_query and self.input_query.strip())
        has_title = bool(self.title and self.title.strip())
        if not has_query and not has_title:
            raise ValueError("Cần ít nhất input_query hoặc title để tạo ticket.")
        return self


class TicketUpdate(BaseModel):
    """Các field được phép cập nhật (Support / Admin)."""

    title: Optional[str] = Field(default=None, min_length=3, max_length=255)
    description: Optional[str] = Field(default=None, min_length=5)
    type: Optional[TicketType] = None
    priority: Optional[TicketPriority] = None


class TicketResponse(BaseModel):
    """Response một ticket (sau khi đã lưu DB)."""

    id: str
    title: str
    description: str
    type: Optional[TicketType] = None
    priority: TicketPriority
    status: TicketStatus
    created_by: str
    assigned_to: Optional[str] = None
    created_at: datetime
    ticket_created_datetime: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TicketList(BaseModel):
    """Danh sách ticket (kiểu phân trang đơn giản)."""

    items: List[TicketResponse]
    total: int

