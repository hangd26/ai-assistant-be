from __future__ import annotations

from typing import Any, Dict, Literal, Optional

from langgraph.graph import END, StateGraph

from app.graph.checkpointer import get_checkpointer
from app.graph.nodes import (
    approval_gate_node,
    close_node,
    execute_node,
    need_info_node,
    plan_node,
    triage_node,
)
from app.graph.state import TicketState


# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------

def route_after_triage(state: TicketState) -> Literal["need_info", "plan"]:
    """Thiếu field → NeedInfo; đủ thông tin → Plan."""
    missing_fields = state.get("missing_fields") or []
    return "need_info" if missing_fields else "plan"


def route_after_need_info(state: TicketState) -> Literal["resume_triage", "wait"]:
    """
    Sau need_info:
    - Vẫn thiếu field → wait (END, giữ checkpoint)
    - Đã bổ sung đủ → quay lại triage
    """
    missing_fields = state.get("missing_fields") or []
    return "wait" if missing_fields else "resume_triage"


def route_after_approval(
    state: TicketState,
) -> Literal["execute", "rejected", "pending"]:
    """approved → execute; rejected → close; pending → END (chờ interrupt)."""
    approval_status = (state.get("approval_status") or "pending").lower()
    if approval_status == "approved":
        return "execute"
    if approval_status == "rejected":
        return "rejected"
    return "pending"


# ---------------------------------------------------------------------------
# Build graph
# ---------------------------------------------------------------------------

def build_graph() -> StateGraph:
    """Xây StateGraph workflow ticket (chưa compile)."""
    workflow = StateGraph(TicketState)

    workflow.add_node("triage", triage_node)
    workflow.add_node("need_info", need_info_node)
    workflow.add_node("plan", plan_node)
    workflow.add_node("approval_gate", approval_gate_node)
    workflow.add_node("execute", execute_node)
    workflow.add_node("close", close_node)

    workflow.set_entry_point("triage")

    workflow.add_conditional_edges(
        "triage",
        route_after_triage,
        {
            "need_info": "need_info",
            "plan": "plan",
        },
    )

    workflow.add_conditional_edges(
        "need_info",
        route_after_need_info,
        {
            "resume_triage": "triage",
            "wait": END,
        },
    )

    workflow.add_edge("plan", "approval_gate")

    # approval_gate_node nên gọi interrupt() khi cần chờ người duyệt.
    # pending → END để giữ checkpoint; resume sau khi có quyết định.
    workflow.add_conditional_edges(
        "approval_gate",
        route_after_approval,
        {
            "execute": "execute",
            "rejected": "close",
            "pending": END,
        },
    )

    workflow.add_edge("execute", "close")
    workflow.add_edge("close", END)

    return workflow


# ---------------------------------------------------------------------------
# Compiled graph (singleton)
# ---------------------------------------------------------------------------

_compiled_graph = None


def get_compiled_graph():
    """
    Compile graph 1 lần với checkpointer.
    Dev: MemorySaver / SQLite. Prod: Postgres checkpointer.
    """
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_graph().compile(checkpointer=get_checkpointer())
    return _compiled_graph


# Giữ tương thích import cũ: from app.graph.graph import graph
graph = get_compiled_graph()


def _thread_config(ticket_id: str) -> Dict[str, Any]:
    """Mỗi ticket = 1 thread_id để resume đúng checkpoint."""
    return {"configurable": {"thread_id": str(ticket_id)}}


# ---------------------------------------------------------------------------
# Public API cho FastAPI
# ---------------------------------------------------------------------------

def start_workflow(ticket_id: str, state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Chạy workflow lần đầu từ entry point (triage).
    Dùng sau khi tạo ticket (status=New).
    """
    compiled = get_compiled_graph()
    config = _thread_config(ticket_id)

    # Đảm bảo ticket_id có trong state
    payload = dict(state)
    payload.setdefault("ticket_id", ticket_id)
    payload.setdefault("status", "New")
    payload.setdefault("messages", [])
    payload.setdefault("missing_fields", [])
    payload.setdefault("planned_actions", [])
    payload.setdefault("tool_call_history", [])

    result = compiled.invoke(payload, config=config)
    return dict(result) if result is not None else payload


def resume_workflow(
    ticket_id: str,
    state_updates: Optional[Dict[str, Any]] = None,
    *,
    approval_status: Optional[str] = None,
    approver_id: Optional[str] = None,
    approval_notes: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Resume checkpoint sau NeedInfo hoặc Approval.

    Ví dụ NeedInfo:
        resume_workflow(tid, state_updates={"extracted_data": {...}, "missing_fields": []})

    Ví dụ Approval:
        resume_workflow(tid, approval_status="approved", approver_id="u-approver-01")
    """
    compiled = get_compiled_graph()
    config = _thread_config(ticket_id)

    updates: Dict[str, Any] = dict(state_updates or {})

    if approval_status is not None:
        updates["approval_status"] = approval_status.lower()
    if approver_id is not None:
        updates["approver_id"] = approver_id
    if approval_notes is not None:
        updates["approval_notes"] = approval_notes

    # LangGraph: truyền update để tiếp tục từ checkpoint
    # Nếu node dùng interrupt(), có thể cần Command(resume=...) tùy version.
    # Cách phổ biến với state update:
    result = compiled.invoke(updates, config=config)
    return dict(result) if result is not None else updates


def get_workflow_snapshot(ticket_id: str) -> Dict[str, Any]:
    """Đọc state hiện tại từ checkpointer (nếu hỗ trợ)."""
    compiled = get_compiled_graph()
    config = _thread_config(ticket_id)
    try:
        snapshot = compiled.get_state(config)
        if snapshot is None:
            return {}
        values = getattr(snapshot, "values", None) or {}
        return dict(values)
    except Exception:
        return {}