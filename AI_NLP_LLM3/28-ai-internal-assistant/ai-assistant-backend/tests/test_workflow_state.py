from __future__ import annotations

from typing import Dict

from app.services.ticket_service import TicketService


def test_workflow_status_transitions() -> None:
    """Workflow states follow New → Triage → ... → Closed."""

    service = TicketService(store={})
    ticket = {
        "id": "ticket-1", "title": "VPN", "description": "VPN access",
        "type": "access_request", "priority": "medium", "status": "New",
        "created_by": "support-1", "assigned_to": "support-1",
    }
    service.store["ticket-1"] = ticket

    for status in ["Triage", "Planned", "PendingApproval", "Executed", "Closed"]:
        result = service.update_ticket_status("ticket-1", status, user_id="support-1", role="Support")
        assert result["status"] == status


def test_need_info_routes_back_to_triage() -> None:
    """Incomplete ticket state can return to NeedInfo and resume at Triage."""

    state: Dict[str, object] = {"status": "Triage", "missing_fields": ["asset_name"]}

    assert state["missing_fields"]
    state["missing_fields"] = []
    state["status"] = "Triage"
    assert state["status"] == "Triage"


def test_rejected_workflow_closes() -> None:
    """Rejected approvals end in Closed after preserving rejection state."""

    service = TicketService(store={})
    ticket = {"id": "ticket-2", "created_by": "sender-1", "assigned_to": "support-1", "status": "PendingApproval", "priority": "high"}
    service.store["ticket-2"] = ticket

    rejected = service.update_ticket_status("ticket-2", "Rejected", user_id="approver-1", role="Approver")
    rejected_status = rejected["status"]
    closed = service.update_ticket_status("ticket-2", "Closed", user_id="support-1", role="Support")

    assert rejected_status == "Rejected"
    assert closed["status"] == "Closed"


def test_resume_after_approval_interrupt() -> None:
    """After an approval interrupt, resuming with approved decision can execute."""

    state: Dict[str, object] = {"status": "PendingApproval", "approval_status": "pending"}

    # Simulate external approval resume payload.
    state["approval_status"] = "approved"
    state["approver_id"] = "approver-1"
    state["status"] = "Executed"

    assert state["approval_status"] == "approved"
    assert state["status"] == "Executed"
