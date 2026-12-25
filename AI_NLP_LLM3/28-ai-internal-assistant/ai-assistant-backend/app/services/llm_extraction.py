from __future__ import annotations

import os
from typing import Any, Dict, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from app.schemas.structured import StructuredTicketOutput

from app.core.config import get_settings



SYSTEM_PROMPT = """Bạn là trợ lý AI nội bộ của công ty, chuyên phân tích yêu cầu hỗ trợ CNTT.

Quy tắc bắt buộc:
- Chỉ trả về đúng schema StructuredTicketOutput, không thêm giải thích ngoài schema.
- ticket_type chỉ được là một trong: software_support, device_request, access_request.
- priority chỉ được là một trong: low, medium, high, urgent.
- Nếu thiếu thông tin quan trọng (tên thiết bị, hệ thống cần truy cập, lý do cấp quyền...), đưa vào missing_fields.
- Không tự cấp quyền, không thực thi hành động; chỉ đề xuất trong suggested_actions.
- Nếu không đủ căn cứ để chọn ticket_type, đặt ticket_type là null và thêm "ticket_type" vào missing_fields; không tự đoán software_support.

Định nghĩa priority:
- low: không ảnh hưởng công việc hàng ngày, có thể chờ.
- medium: ảnh hưởng một số người / quy trình, xử lý trong thời gian hợp lý.
- high: ảnh hưởng nhiều người hoặc quy trình quan trọng, cần nhanh.
- urgent: ảnh hưởng production / bảo mật / nhiều người không làm việc được, xử lý ngay.
"""


settings = get_settings()

def get_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.OPENAI_MODEL,
        api_key=settings.OPENAI_API_KEY,
    )


def extract_ticket_info(
    input_query: str,
    extra_context: Optional[Dict[str, Any]] = None,
) -> StructuredTicketOutput:
    """
    Gọi LLM structured output từ input_query (+ optional extra_context).
    Ném exception nếu LLM/API lỗi — triage_node sẽ chuyển sang trạng thái NeedInfo.
    """
    query = (input_query or "").strip()
    if not query:
        
        return StructuredTicketOutput(
            ticket_type=None,
            priority="medium",
            missing_fields=["title", "description", "ticket_type"],
            summary="Yêu cầu trống",
            reason="Không có nội dung để phân tích",
            suggested_actions=[],
            policy_keywords=[],
            confidence=0.0,
        )

    llm = get_llm().with_structured_output(StructuredTicketOutput)

    user_content = f"Yêu cầu của nhân viên:\n{query}"
    if extra_context:
        
        safe_ctx = {
            k: extra_context[k]
            for k in ("ticket_id", "current_user_role", "requested_by")
            if k in extra_context and extra_context[k] is not None
        }
        if safe_ctx:
            user_content += f"\n\nNgữ cảnh bổ sung:\n{safe_ctx}"

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_content),
    ]

    result: StructuredTicketOutput = llm.invoke(messages)
    return result