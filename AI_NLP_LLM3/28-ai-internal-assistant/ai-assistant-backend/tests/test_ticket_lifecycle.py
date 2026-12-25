from __future__ import annotations

from datetime import timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models import Approval, Ticket, User
from app.schemas.ticket import TicketResponse
from app.services.ticket_service import TicketNotFoundError, TicketPermissionError, TicketService


def test_ticket_type_is_optional_until_selected_or_classified() -> None:
    omitted = TicketService._normalize_create_payload(
        {"title": "Need VPN help", "description": "VPN is not connecting"}
    )
    selected = TicketService._normalize_create_payload(
        {
            "title": "Need app access",
            "description": "Request access to the finance app",
            "type": "access_request",
        }
    )

    assert omitted["type"] is None
    assert selected["type"] == "access_request"
    created = TicketService(store={}).create_ticket(
        {"title": "Need VPN help", "description": "VPN is not connecting"},
        user_id="sender-type-test",
        role="sender",
    )
    assert created["type"] is None


def test_triage_preserves_sender_selected_type(monkeypatch) -> None:
    from app.graph import nodes

    monkeypatch.setattr(
        nodes,
        "extract_ticket_info",
        lambda *_args, **_kwargs: SimpleNamespace(
            ticket_type="software_support",
            priority="high",
            missing_fields=["ticket_type"],
            summary="Request summary",
            reason="Request reason",
            suggested_actions=[],
            policy_keywords=[],
            confidence=0.8,
        ),
    )
    state = {
        "extracted_data": {
            "title": "Need app access",
            "description": "Request access to the finance app",
            "input_query": "Request access to the finance app",
            "sender_selected_type": "access_request",
        }
    }

    result = nodes.triage_node(state)

    assert result["ticket_type"] == "access_request"
    assert result["priority"] == "high"
    assert result["extracted_data"]["ticket_type"] == "access_request"
    assert result["extracted_data"]["priority"] == "high"
    assert result["missing_fields"] == []


def test_triage_does_not_default_uncertain_type_to_software(monkeypatch) -> None:
    from app.graph import nodes

    monkeypatch.setattr(
        nodes,
        "extract_ticket_info",
        lambda *_args, **_kwargs: SimpleNamespace(
            ticket_type=None,
            priority="medium",
            missing_fields=[],
            summary="Request summary",
            reason="Insufficient details",
            suggested_actions=[],
            policy_keywords=[],
            confidence=0.2,
        ),
    )
    state = {
        "extracted_data": {
            "title": "Need support",
            "description": "Please help with this request",
            "input_query": "Please help with this request",
        }
    }

    result = nodes.triage_node(state)

    assert result["ticket_type"] is None
    assert "ticket_type" in result["missing_fields"]
    assert result["status"] == "NeedInfo"


def _session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)()


def _user(user_id: str, role: str) -> User:
    return User(
        id=user_id,
        username=user_id,
        email=f"{user_id}@example.test",
        role=role,
        hashed_password="hash",
    )


def test_approver_can_view_pending_and_executed_tickets() -> None:
    engine, db = _session()
    approver = _user("approver-visibility", "approver")
    sender = _user("sender-visibility", "sender")
    pending = Ticket(
        id="ticket-awaiting-approval",
        title="Awaiting approval",
        description="Description long enough",
        type="device_request",
        priority="medium",
        status="PendingApproval",
        created_by="sender-visibility",
    )
    executed = Ticket(
        id="ticket-approved-executed",
        title="Approved and executed",
        description="Description long enough",
        type="device_request",
        priority="medium",
        status="Executed",
        created_by="sender-visibility",
    )
    rejected = Ticket(
        id="ticket-approval-rejected",
        title="Rejected request",
        description="Description long enough",
        type="device_request",
        priority="medium",
        status="Rejected",
        created_by="sender-visibility",
    )
    closed_after_execution = Ticket(
        id="ticket-approved-closed",
        title="Approved and executed",
        description="Description long enough",
        type="device_request",
        priority="medium",
        status="Closed",
        created_by="sender-visibility",
    )
    triage = Ticket(
        id="ticket-not-for-approver",
        title="Still in triage",
        description="Description long enough",
        type="device_request",
        priority="medium",
        status="Triage",
        created_by="sender-visibility",
    )
    db.add_all([approver, sender, pending, executed, rejected, closed_after_execution, triage])
    db.commit()

    service = TicketService(db=db)
    visible = service.list_tickets(user_id=approver.id, role=approver.role)
    visible_ids = {ticket["id"] for ticket in visible}

    assert visible_ids == {pending.id, executed.id, rejected.id, closed_after_execution.id}
    assert service.get_ticket(executed.id, user_id=approver.id, role=approver.role)["status"] == "Executed"
    assert service.get_ticket(rejected.id, user_id=approver.id, role=approver.role)["status"] == "Rejected"
    assert service.get_ticket(closed_after_execution.id, user_id=approver.id, role=approver.role)["status"] == "Closed"
    with pytest.raises(TicketPermissionError):
        service.get_ticket(triage.id, user_id=approver.id, role=approver.role)

    db.close()
    engine.dispose()


def test_support_can_list_and_open_tickets_in_all_statuses() -> None:
    engine, db = _session()
    support = _user("support-all-statuses", "support")
    assigned_support = _user("support-assigned-elsewhere", "support")
    sender = _user("sender-all-statuses", "sender")
    statuses = [
        "New", "Triage", "NeedInfo", "Planned", "PendingApproval",
        "Executed", "Rejected", "Closed",
    ]
    tickets = [
        Ticket(
            id=f"ticket-support-{status.lower()}",
            title=f"Ticket {status}",
            description="Description long enough",
            type="device_request",
            priority="medium",
            status=status,
            created_by=sender.id,
            assigned_to=assigned_support.id,
        )
        for status in statuses
    ]
    db.add_all([support, assigned_support, sender, *tickets])
    db.commit()

    service = TicketService(db=db)
    visible = service.list_tickets(user_id=support.id, role=support.role)
    visible_ids = {ticket["id"] for ticket in visible}

    assert visible_ids == {ticket.id for ticket in tickets}
    need_info = next(ticket for ticket in tickets if ticket.status == "NeedInfo")
    assert service.get_ticket(need_info.id, user_id=support.id, role=support.role)["status"] == "NeedInfo"

    db.close()
    engine.dispose()


def test_soft_delete_hides_ticket_for_all_roles_and_retains_approval() -> None:
    engine, db = _session()
    sender = _user("sender-1", "sender")
    support = _user("support-1", "support")
    approver = _user("approver-1", "approver")
    admin = _user("admin-1", "admin")
    pending = Ticket(
        id="ticket-pending",
        title="Pending request",
        description="Description long enough",
        type="device_request",
        priority="medium",
        status="PendingApproval",
        created_by=sender.id,
        assigned_to=support.id,
    )
    db.add_all([sender, support, approver, admin, pending])
    db.flush()
    approval = Approval(
        id="approval-pending",
        ticket_id=pending.id,
        approver_id=approver.id,
        payload_hash="0" * 64,
        decision="pending",
    )
    db.add(approval)
    db.commit()

    TicketService(db=db).delete_ticket(
        pending.id, user_id=admin.id, role=admin.role
    )

    assert db.query(Approval).filter(Approval.id == approval.id).one()
    for user in (sender, support, approver, admin):
        visible = TicketService(db=db).list_tickets(user_id=user.id, role=user.role)
        assert pending.id not in {ticket["id"] for ticket in visible}
        with pytest.raises(TicketNotFoundError):
            TicketService(db=db).get_ticket(
                pending.id, user_id=user.id, role=user.role
            )

    db.close()
    engine.dispose()


def test_only_admin_can_delete_active_and_executed_tickets() -> None:
    engine, db = _session()
    sender = _user("sender-2", "sender")
    support = _user("support-2", "support")
    admin = _user("admin-2", "admin")
    approver = _user("approver-2", "approver")
    deletable = Ticket(
        id="ticket-planned",
        title="Planned request",
        description="Description long enough",
        type="software_support",
        priority="low",
        status="Planned",
        created_by=sender.id,
        assigned_to=support.id,
    )
    executed = Ticket(
        id="ticket-executed",
        title="Executed request",
        description="Description long enough",
        type="software_support",
        priority="low",
        status="Executed",
        created_by=sender.id,
        assigned_to=support.id,
    )
    closed_after_execution = Ticket(
        id="ticket-closed-executed",
        title="Closed after execution",
        description="Description long enough",
        type="software_support",
        priority="low",
        status="Closed",
        created_by=sender.id,
        assigned_to=support.id,
    )
    db.add_all([sender, support, admin, approver, deletable, executed, closed_after_execution])
    db.commit()
    db.add(
        Approval(
            id="approval-closed-executed",
            ticket_id=closed_after_execution.id,
            approver_id=approver.id,
            payload_hash="0" * 64,
            decision="approved",
        )
    )
    db.commit()
    service = TicketService(db=db)

    with pytest.raises(TicketPermissionError, match="Chỉ Admin"):
        service.delete_ticket(deletable.id, user_id=support.id, role=support.role)
    service.delete_ticket(deletable.id, user_id=admin.id, role=admin.role)
    service.delete_ticket(executed.id, user_id=admin.id, role=admin.role)
    service.delete_ticket(closed_after_execution.id, user_id=admin.id, role=admin.role)

    assert deletable.is_deleted is True
    assert executed.is_deleted is True
    assert closed_after_execution.is_deleted is True
    db.close()
    engine.dispose()


def test_ticket_created_datetime_is_persisted_and_returned() -> None:
    engine, db = _session()
    sender = _user("sender-timestamp", "sender")
    ticket = Ticket(
        id="ticket-timestamp",
        title="Timestamp ticket",
        description="Description long enough",
        type="software_support",
        priority="medium",
        status="New",
        created_by=sender.id,
    )
    db.add_all([sender, ticket])
    db.commit()
    db.refresh(ticket)

    response = TicketResponse.model_validate(
        TicketService(db=db).get_ticket(
            ticket.id, user_id=sender.id, role=sender.role
        )
    )

    assert ticket.ticket_created_datetime is not None
    assert ticket.created_at == ticket.ticket_created_datetime
    assert response.ticket_created_datetime.utcoffset().total_seconds() == 7 * 60 * 60
    assert (
        response.ticket_created_datetime.astimezone(timezone.utc).replace(tzinfo=None)
        == ticket.ticket_created_datetime
    )

    memory_ticket = TicketService(store={}).create_ticket(
        {"title": "In-memory timestamp", "description": "Description"},
        user_id=sender.id,
        role="sender",
    )
    assert memory_ticket["ticket_created_datetime"].utcoffset().total_seconds() == 7 * 60 * 60
    db.close()
    engine.dispose()
