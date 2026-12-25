from __future__ import annotations

from typing import Any, Dict

import pytest

from app.core.security import can_view_ticket
from app.services.ticket_service import TicketPermissionError, TicketService


def test_sender_only_views_owned_ticket(users: Dict[str, Any], sample_ticket: Dict[str, Any]) -> None:
    """RBAC: Sender may view only tickets created by the same user."""

    sender = users["sender"]
    assert can_view_ticket(sender, sample_ticket)

    other_ticket = {**sample_ticket, "created_by": "sender-2"}
    assert not can_view_ticket(sender, other_ticket)


def test_support_views_tickets_across_statuses_and_assignments(users: Dict[str, Any], sample_ticket: Dict[str, Any]) -> None:
    """RBAC: Support can view all tickets regardless of status or assignee."""

    support = users["support"]
    assert can_view_ticket(support, sample_ticket)
    assert can_view_ticket(support, {**sample_ticket, "assigned_to": "support-2"})
    assert can_view_ticket(support, {**sample_ticket, "status": "NeedInfo"})


def test_approver_views_pending_and_completed_ticket_history(users: Dict[str, Any], sample_ticket: Dict[str, Any]) -> None:
    """RBAC: Approver may view pending, executed, rejected, and closed tickets."""

    approver = users["approver"]
    assert can_view_ticket(approver, sample_ticket)
    assert can_view_ticket(approver, {**sample_ticket, "status": "Executed"})
    assert can_view_ticket(approver, {**sample_ticket, "status": "Rejected"})
    assert can_view_ticket(approver, {**sample_ticket, "status": "Closed"})
    assert not can_view_ticket(approver, {**sample_ticket, "status": "Triage"})


def test_ticket_service_rejects_other_sender(users: Dict[str, Any]) -> None:
    """Service-level guard rejects Sender access to another user's ticket."""

    store = {"ticket-1": {"id": "ticket-1", "created_by": "sender-1", "assigned_to": None, "status": "New", "priority": "medium"}}
    service = TicketService(store)

    with pytest.raises(TicketPermissionError):
        service.get_ticket("ticket-1", user_id="sender-2", role="Sender")
