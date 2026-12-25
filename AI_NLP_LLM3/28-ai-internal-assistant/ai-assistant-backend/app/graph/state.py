from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, TypedDict


class TriageResult(TypedDict, total=False):
    """Nơi chứa kết quả triage từ Pydantic structured-output hoặc LLM."""

    ticket_type: Optional[Literal["software_support", "device_request", "access_request"]]
    priority: Literal["low", "medium", "high", "urgent"]
    missing_fields: List[str]
    summary: str


class TicketState(TypedDict, total=False):
    """Trạng thái theo ticket workflow."""

    ticket_id: str
    status: Literal["New", "Triage", "NeedInfo", "Planned", "PendingApproval", "Executed", "Rejected", "Closed"]
    priority: Optional[Literal["low", "medium", "high", "urgent"]]
    ticket_type: Optional[Literal["software_support", "device_request", "access_request"]]
    extracted_data: Dict[str, Any]
    triage_result: Optional[TriageResult]
    missing_fields: List[str]
    need_info_question: Optional[str]
    planned_actions: List[Dict[str, Any]]
    approval_status: Optional[Literal["pending", "approved", "rejected"]]
    approver_id: Optional[str]
    approval_notes: Optional[str]
    approval_payload: Optional[Dict[str, Any]]
    approved_payload_hash: Optional[str]
    tool_call_history: List[Dict[str, Any]]
    idempotency_key: Optional[str]
    plan_context: Dict[str, Any]
    execution_result: Dict[str, Any]
    messages: List[Dict[str, Any]]
    current_user_role: str
    current_user_id: str
    created_by_id: str
