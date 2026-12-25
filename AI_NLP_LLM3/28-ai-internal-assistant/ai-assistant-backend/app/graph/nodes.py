from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any, Dict, List

from app.graph.state import TicketState
from app.services.llm_extraction import extract_ticket_info
from app.tools.asset_tool import lookup_asset_permission
from app.tools.draft_tool import draft_action
from app.tools.execute_tool import execute_simulated_action
from app.tools.policy_tool import read_policy
from app.tools.related_ticket_tool import find_related_tickets

try:
    from langgraph.types import interrupt
except ImportError:  
    def interrupt(payload: Dict[str, Any]) -> Dict[str, Any]:
        """Fallback: không pause, trả pending để graph END ở approval."""
        return {"status": "pending", "approver_id": None, "notes": None}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _append_message(state: TicketState, role: str, content: str) -> None:
    messages: List[Dict[str, Any]] = state.setdefault("messages", [])
    messages.append({"role": role, "content": content})


def _tool_error_history(state: TicketState, tool_name: str, error: Exception) -> None:
    state.setdefault("tool_call_history", []).append({
        "tool": tool_name,
        "success": False,
        "error": str(error),
    })


def _safe_read_policy(state: TicketState, ticket_type: str | None, keywords: List[str] | None = None) -> Any:
    """Gọi read_policy với nhiều kiểu tham số để tránh lệch chữ ký tool."""
    category = {
        "software_support": "software",
        "device_request": "device",
        "access_request": "access",
    }.get(str(ticket_type) if ticket_type else "", None)
    keyword = (keywords or [str(ticket_type or "")])[0] if (keywords or ticket_type) else None
    keyword = str(keyword).replace("_", " ") if keyword else None

    try:
        return read_policy(state, category=category, keyword=keyword)
    except TypeError:
        try:
            return read_policy(state, keywords=keywords or ([keyword] if keyword else []))
        except TypeError:
            return read_policy(state)


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

def triage_node(state: TicketState) -> TicketState:
    """
    LLM hiểu input_query → trích xuất structured data →
    thiếu field thì NeedInfo; đủ thì ghi plan sơ bộ (plan_node sẽ gọi tool đầy đủ).
    """
    state["status"] = "Triage"

    extracted = state.get("extracted_data") or {}
    title = extracted.get("title") or state.get("title") or ""
    description = extracted.get("description") or state.get("description") or ""
    input_query = (extracted.get("input_query") or f"{title}\n{description}").strip()

    if not input_query:
        state["missing_fields"] = ["title", "description"]
        state["status"] = "NeedInfo"
        state["need_info_question"] = "Vui lòng mô tả rõ yêu cầu của bạn."
        return state

    # --- LLM structured extraction (service) ---
    try:
        llm_result = extract_ticket_info(
            input_query,
            extra_context={
                "current_user_role": state.get("current_user_role"),
                "ticket_id": state.get("ticket_id"),
            },
        )
    except Exception as exc:
        state["missing_fields"] = ["llm_extraction_failed"]
        state["status"] = "NeedInfo"
        state["need_info_question"] = (
            "Hệ thống tạm thời không phân tích được yêu cầu. Vui lòng bổ sung chi tiết."
        )
        _append_message(state, "system", f"LLM extraction error: {exc}")
        return state

    if llm_result is None:
        state["missing_fields"] = ["llm_extraction_failed"]
        state["status"] = "NeedInfo"
        state["need_info_question"] = "Không nhận được kết quả phân tích. Vui lòng mô tả rõ hơn."
        return state

    sender_selected_type = extracted.get("sender_selected_type")
    ticket_type = sender_selected_type or llm_result.ticket_type
    priority = llm_result.priority
    missing_fields = list(llm_result.missing_fields or [])
    if sender_selected_type:
        missing_fields = [field for field in missing_fields if field != "ticket_type"]
    elif not ticket_type and "ticket_type" not in missing_fields:
        missing_fields.append("ticket_type")

    state["ticket_type"] = ticket_type
    state["priority"] = priority
    state["missing_fields"] = missing_fields
    state["extracted_data"] = {
        **extracted,
        "title": title or extracted.get("title"),
        "description": description or extracted.get("description"),
        "input_query": input_query,
        "sender_selected_type": sender_selected_type,
        "ticket_type": ticket_type,
        "priority": priority,
        "summary": getattr(llm_result, "summary", None),
        "reason": getattr(llm_result, "reason", None),
        "suggested_actions": list(getattr(llm_result, "suggested_actions", None) or []),
        "policy_keywords": list(getattr(llm_result, "policy_keywords", None) or []),
        "confidence": getattr(llm_result, "confidence", None),
    }
    state["triage_result"] = {
        "ticket_type": ticket_type,
        "priority": priority,
        "missing_fields": missing_fields,
        "summary": getattr(llm_result, "summary", None),
    }

    if missing_fields:
        state["status"] = "NeedInfo"
        state["need_info_question"] = (
            f"Cần bổ sung các thông tin sau: {', '.join(missing_fields)}"
        )
        _append_message(state, "assistant", state["need_info_question"])
        return state

    # Plan sơ bộ từ LLM (plan_node sẽ gọi tools và có thể ghi đè planned_actions)
    planned_actions: List[Dict[str, Any]] = []
    for action in (getattr(llm_result, "suggested_actions", None) or []):
        planned_actions.append({
            "action": action,
            "source": "llm",
            "requires_approval": ticket_type in {"device_request", "access_request"}
            or priority in {"high", "urgent"},
        })
    state["planned_actions"] = planned_actions
    state["status"] = "Planned"
    _append_message(
        state,
        "assistant",
        f"Đã phân loại: {ticket_type} | Ưu tiên: {priority}. "
        f"Tóm tắt: {getattr(llm_result, 'summary', '')}",
    )
    return state


def need_info_node(state: TicketState) -> TicketState:
    """Chuẩn bị câu hỏi NeedInfo; graph route wait → END để chờ user."""
    state["status"] = "NeedInfo"
    missing_fields = state.get("missing_fields") or []

    if not missing_fields:
        state["need_info_question"] = None
        return state

    field_labels = {
        "title": "tiêu đề",
        "description": "mô tả chi tiết",
        "requested_by": "người yêu cầu",
        "asset_name": "tên thiết bị / phần mềm",
        "system_name": "hệ thống cần truy cập",
        "reason": "lý do yêu cầu",
        "llm_extraction_failed": "mô tả chi tiết hơn (hệ thống chưa phân tích được)",
    }
    readable = [field_labels.get(f, f) for f in missing_fields]
    question = "Vui lòng bổ sung thông tin còn thiếu: " + ", ".join(readable) + "."

    state["need_info_question"] = question
    _append_message(state, "assistant", question)
    # Không bắt buộc interrupt ở đây: route_after_need_info → END đã đủ để pause.
    return state


def plan_node(state: TicketState) -> TicketState:
    """Gọi tools: policy, asset, related tickets, draft → planned_actions."""
    state["status"] = "Planned"
    state.setdefault("tool_call_history", [])

    ticket_id = state.get("ticket_id", "unknown-ticket")
    ticket_type = state.get("ticket_type")
    extracted = state.get("extracted_data") or {}
    keywords = list(extracted.get("policy_keywords") or [])
    if ticket_type and str(ticket_type) not in keywords:
        keywords.append(str(ticket_type))

    tool_results: Dict[str, Any] = {}

    try:
        tool_results["read_policy"] = _safe_read_policy(state, ticket_type, keywords)
        state["tool_call_history"].append({
            "tool": "read_policy",
            "success": True,
            "output": tool_results["read_policy"],
        })
    except Exception as exc:
        _tool_error_history(state, "read_policy", exc)

    try:
        asset_name = extracted.get("asset_name")
        if not asset_name:
            asset_name = {
                "software_support": "Slack Workspace",
                "device_request": "MacBook Pro 14",
                "access_request": "Slack Workspace",
            }.get(str(ticket_type))
        tool_results["lookup_asset_permission"] = lookup_asset_permission(
            state,
            asset_name=str(asset_name) if asset_name else None,
            user_id=extracted.get("requested_by"),
        )
        state["tool_call_history"].append({
            "tool": "lookup_asset_permission",
            "success": True,
            "output": tool_results["lookup_asset_permission"],
        })
    except Exception as exc:
        _tool_error_history(state, "lookup_asset_permission", exc)

    try:
        keyword = str(ticket_type or "").replace("_", " ") or None
        tool_results["find_related_tickets"] = find_related_tickets(
            state,
            ticket_id=ticket_id,
            keyword=keyword,
        )
        state["tool_call_history"].append({
            "tool": "find_related_tickets",
            "success": True,
            "output": tool_results["find_related_tickets"],
        })
    except Exception as exc:
        _tool_error_history(state, "find_related_tickets", exc)

    try:
        tool_results["draft_action"] = draft_action(
            state,
            ticket_id=ticket_id,
            assignee=str(extracted.get("assignee") or ""),
        )
        state["tool_call_history"].append({
            "tool": "draft_action",
            "success": True,
            "output": tool_results["draft_action"],
        })
    except Exception as exc:
        _tool_error_history(state, "draft_action", exc)

    drafted = (tool_results.get("draft_action") or {}).get("draft") or {}
    planned_actions: List[Dict[str, Any]] = list(drafted.get("actions") or [])
    if not planned_actions:
        planned_actions = list(state.get("planned_actions") or [])
    if not planned_actions:
        planned_actions = [{"action": "review_and_execute", "status": "draft"}]

    state["planned_actions"] = planned_actions
    state["plan_context"] = tool_results  # type: ignore[typeddict-unknown-key]
    _append_message(state, "assistant", "Đã lập kế hoạch và thu thập ngữ cảnh từ tools.")
    return state


def approval_gate_node(state: TicketState) -> TicketState:
    """Hash payload + interrupt chờ Approver. RBAC thật nằm ở API decide."""
    state["status"] = "PendingApproval"

    payload: Dict[str, Any] = {
        "ticket_id": state.get("ticket_id"),
        "priority": state.get("priority"),
        "ticket_type": state.get("ticket_type"),
        "planned_actions": state.get("planned_actions") or [],
    }
    state["approval_payload"] = payload
    payload_bytes = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    state["approved_payload_hash"] = hashlib.sha256(payload_bytes).hexdigest()
    state.setdefault("approval_status", "pending")

    if state.get("approval_status") == "rejected":
        state["status"] = "Rejected"
    elif state.get("approval_status") == "approved":
        state["status"] = "PendingApproval"  # sẽ chuyển sang Executed ở node tiếp theo



    if state.get("approval_status") != "pending":
        return state

    created_by = state.get("created_by_id") or state.get("current_user_id")
    approver_id = state.get("approver_id")
    if approver_id and created_by and approver_id == created_by:
        raise PermissionError("Người tạo ticket không được tự duyệt.")

    decision = interrupt({
        "kind": "approval_required",
        "ticket_id": state.get("ticket_id"),
        "payload_hash": state["approved_payload_hash"],
        "payload": payload,
    })

    if isinstance(decision, dict):
        status = (decision.get("status") or decision.get("approval_status") or "pending")
        state["approval_status"] = str(status).lower()
        if decision.get("approver_id") is not None:
            state["approver_id"] = decision.get("approver_id")
        if decision.get("notes") is not None:
            state["approval_notes"] = decision.get("notes")

    if state.get("approver_id") and created_by and state["approver_id"] == created_by:
        raise PermissionError("Người tạo ticket không được tự duyệt.")

    return state


def execute_node(state: TicketState) -> TicketState:
    """Chỉ chạy sau approved; bảo vệ bằng idempotency + hash."""
    if str(state.get("approval_status") or "").lower() != "approved":
        raise PermissionError("Chỉ thực thi hành động đã được phê duyệt.")

    ticket_id = state.get("ticket_id")
    if not ticket_id:
        raise ValueError("ticket_id is required before execution.")

    idempotency_key = state.get("idempotency_key") or f"{ticket_id}:execute:{uuid.uuid4().hex}"
    state["idempotency_key"] = idempotency_key

    result = execute_simulated_action(
        state,
        ticket_id=ticket_id,
        action="execute_simulated_action",
        idempotency_key=idempotency_key,
        payload=state.get("approval_payload") or {},
    )

    state["status"] = "Executed"
    state["execution_result"] = result  # type: ignore[typeddict-unknown-key]
    _append_message(state, "assistant", "Đã thực thi với bảo vệ idempotency.")
    return state


def close_node(state: TicketState) -> TicketState:
    approval_status = str(state.get("approval_status") or "").lower()

    if approval_status == "rejected":
        state["status"] = "Rejected"
        _append_message(state, "assistant", "Ticket đã bị từ chối.")
    else:
        
        state["status"] = "Closed"
        _append_message(state, "assistant", "Ticket đã được đóng.")

    return state

