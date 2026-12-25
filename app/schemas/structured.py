from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class StructuredTicketOutput(BaseModel):
    """Kết quả LLM trích xuất từ input_query."""

    ticket_type: Optional[Literal["software_support", "device_request", "access_request"]] = None
    priority: Literal["low", "medium", "high", "urgent"]
    missing_fields: List[str] = Field(default_factory=list)
    reason: str = Field(description="Lý do chọn priority và ticket_type")
    suggested_action: List[str] = Field(
        default_factory=list,
        description="Các hành động đề xuất (chưa thực thi)"
    )
    policy_keywords: List[str] = Field(
        default_factory=list,
        description="Các từ khóa liên quan đến chính sách"
    )
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
