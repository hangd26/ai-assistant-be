from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Optional

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.prebuilt import create_react_agent

from app.services.llm_extraction import get_llm
from app.tools.chat_tools import build_chat_tools


SYSTEM_PROMPT = """Bạn là trợ lý AI nội bộ của công ty.

Hãy chủ động dùng tools để hỗ trợ người dùng:
- Dùng tool_read_policy cho câu hỏi về chính sách/quy trình. 
  - Nếu user hỏi "danh sách chính sách", "12 chính sách", "tất cả policy" → gọi với keyword rỗng hoặc "danh sách".
  - Khi nhận kết quả, tóm tắt ngắn gọn tất cả policies bằng tiếng Việt (kể cả số lượng).
- Dùng tool_get_workflow_knowledge khi user hỏi về quy trình xử lý, các bước, điều kiện phê duyệt theo loại ticket.
- Dùng tool_create_ticket khi người dùng yêu cầu tạo hoặc đăng ký một ticket.
- Nếu tool_create_ticket trả về missing_fields hoặc need_info_question, hãy hỏi user bổ sung thông tin.
- Khi user cung cấp thông tin bổ sung, gọi tool_update_ticket_info với ticket_id và nội dung mới.
- Sau khi ticket đủ thông tin (hoặc sau update), nếu role hỗ trợ/duyệt/admin, gọi tool_draft_action.
- Dùng tool_get_ticket_status để kiểm tra trạng thái ticket.
- Dùng tool_get_my_assignments khi user hỏi họ đang được phân công ticket/công việc nào.
- Dùng tool_confirm_execution khi người dùng xác nhận thực thi và user có quyền approver/admin.

Không tự thực thi hành động khi chưa có xác nhận. Luôn trả lời ngắn gọn, rõ ràng bằng tiếng Việt.
Khi đã có draft, trình bày các bước và kết thúc bằng câu hỏi: “Bạn có đồng ý thực thi kế hoạch này không?”

- Khi user nói “Đồng ý thực thi”, “Xác nhận”, “OK thực thi ticket TKT-xxx” → gọi ngay tool_confirm_execution với ticket_id.
- Không bao giờ tự động thực thi nếu chưa có xác nhận rõ ràng từ user có quyền approver/admin.
- Nếu tool trả về error, hãy báo lại cho user bằng tiếng Việt rõ ràng.

- Khi user là approver hoặc admin và yêu cầu duyệt ticket (ví dụ: "duyệt ticket này", "đồng ý duyệt", "approve ticket TKT-xxx"):
  → Gọi tool_approve_ticket với ticket_id tương ứng.
- Chỉ gọi tool_confirm_execution khi ticket đã được duyệt trước đó và user yêu cầu thực thi.
"""


def _extract_text(content: Any) -> str:
    """Trích text sạch từ content của AIMessage (hỗ trợ reasoning model)."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, dict):
                if item.get("type") == "text" and item.get("text"):
                    parts.append(str(item["text"]))
                elif isinstance(item.get("text"), str):
                    parts.append(item["text"])
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(p for p in parts if p).strip()
    return str(content).strip()


def _history_messages(history: Iterable[Dict[str, str]]) -> List[Any]:
    messages: List[Any] = []
    for item in history:
        role = (item.get("role") or "user").lower()
        content = item.get("content") or ""
        if role == "assistant":
            messages.append(AIMessage(content=content))
        else:
            messages.append(HumanMessage(content=content))
    return messages


def _parse_tool_json(content: Any) -> Dict[str, Any]:
    if isinstance(content, dict):
        return content
    if isinstance(content, str):
        try:
            parsed = json.loads(content)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def run_chat_agent(
    message: str,
    *,
    history: Iterable[Dict[str, str]],
    current_user_id: str,
    current_user_role: str,
) -> Dict[str, Any]:
    state: Dict[str, Any] = {
        "current_user_id": current_user_id,
        "current_user_role": current_user_role,
    }
    tools = build_chat_tools(state)
    agent = create_react_agent(get_llm(), tools)

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        *_history_messages(history),
        HumanMessage(content=message),
    ]

    result = agent.invoke({"messages": messages})

    result_messages = result.get("messages", []) if isinstance(result, dict) else []
    reply = ""
    for item in reversed(result_messages):
        if isinstance(item, AIMessage) and item.content:
            extracted = _extract_text(item.content)
            if extracted:
                reply = extracted
                break

    draft_pending: Optional[Dict[str, Any]] = None
    policies: Optional[List[Dict[str, Any]]] = None

    for item in result_messages:
        if not isinstance(item, ToolMessage):
            continue
        payload = _parse_tool_json(item.content)

        if getattr(item, "name", None) == "tool_read_policy":
            found = payload.get("policies")
            if isinstance(found, list):
                policies = found[:3]

        if getattr(item, "name", None) == "tool_draft_action":
            draft = payload.get("draft")
            if isinstance(draft, dict):
                draft_pending = draft

    requires_confirmation = draft_pending is not None

    if not reply:
        reply = "Xin lỗi, tôi chưa thể tạo phản hồi lúc này."

    return {
        "reply": reply,
        "draft_pending": draft_pending,
        "requires_confirmation": requires_confirmation,
        "policies": policies,
    }
