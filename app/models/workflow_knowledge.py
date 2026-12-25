"""Workflow knowledge stored in DB for AI retrieval.

Chạy migration hoặc create_all để tạo bảng.
Sau đó seed dữ liệu bằng script hoặc seed_loader.
"""
from __future__ import annotations

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class WorkflowKnowledge(Base):
    """Kiến thức quy trình theo loại ticket / bước xử lý.
    
    Dùng để AI (tool_get_workflow_knowledge) trả lời chính xác
    về các bước, điều kiện, và policy liên quan.
    """

    __tablename__ = "workflow_knowledge"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    ticket_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    step_order: Mapped[int] = mapped_column(nullable=False, default=1)
    step_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    related_policies: Mapped[str | None] = mapped_column(Text, nullable=True)  
    conditions: Mapped[str | None] = mapped_column(Text, nullable=True)  
    owner_role: Mapped[str | None] = mapped_column(String(50), nullable=True)  
