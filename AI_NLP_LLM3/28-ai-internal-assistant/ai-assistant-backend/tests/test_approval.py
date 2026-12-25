from __future__ import annotations

import asyncio
from typing import Any, Dict

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.approvals import decide_approval, list_pending_approvals
from app.core.database import Base
from app.core.security import calculate_payload_hash, can_approve_ticket
from app.models import Approval, Ticket, User
from app.schemas.approval import ApprovalDecision
from app.services.approval_service import (
    ApprovalPayloadChangedError,
    ApprovalPermissionError,
    ApprovalService,
)


def test_creator_cannot_approve_own_ticket(users: Dict[str, Any], sample_ticket: Dict[str, Any]) -> None:
    """Security rule: the ticket creator cannot approve self-created work."""

    sender = users["sender"]
    assert not can_approve_ticket(sender, sample_ticket)

    payload = {"ticket_id": sample_ticket["id"], "actions": ["grant_vpn"]}
    service = ApprovalService(store={})
    request = service.create_approval_request(
        ticket_id=sample_ticket["id"],
        created_by_id=sample_ticket["created_by"],
        payload=payload,
    )

    with pytest.raises(ApprovalPermissionError):
        service.decide_approval(
            request["id"], "approve",
            approver_id="sender-1", approver_role="Approver", payload=payload,
        )


def test_different_approver_can_approve(users: Dict[str, Any], sample_ticket: Dict[str, Any]) -> None:
    """A distinct Approver with the correct role may approve PendingApproval."""

    approver = users["approver"]
    assert can_approve_ticket(approver, sample_ticket)

    payload = {"ticket_id": sample_ticket["id"], "actions": ["grant_vpn"]}
    service = ApprovalService(store={})
    request = service.create_approval_request(ticket_id=sample_ticket["id"], created_by_id="sender-1", payload=payload)
    result = service.decide_approval(request["id"], "approve", approver_id=approver.id, approver_role=approver.role, payload=payload)

    assert result["decision"] == "approved"
    assert result["approver_id"] == approver.id


def test_admin_can_approve(users: Dict[str, Any], sample_ticket: Dict[str, Any]) -> None:
    """An Admin may approve a pending ticket when they are not its creator."""

    admin = users["admin"]
    payload = {"ticket_id": sample_ticket["id"], "actions": ["grant_vpn"]}
    service = ApprovalService(store={})
    request = service.create_approval_request(
        ticket_id=sample_ticket["id"],
        created_by_id=sample_ticket["created_by"],
        payload=payload,
    )

    result = service.decide_approval(
        request["id"],
        "approve",
        approver_id=admin.id,
        approver_role=admin.role,
        payload=payload,
    )

    assert result["decision"] == "approved"
    assert result["approver_id"] == admin.id


def test_changed_payload_requires_new_approval(sample_ticket: Dict[str, Any]) -> None:
    """Payload changes invalidate the original approval hash."""

    original = {"ticket_id": sample_ticket["id"], "actions": ["grant_vpn"]}
    service = ApprovalService(store={})
    request = service.create_approval_request(ticket_id=sample_ticket["id"], created_by_id="sender-1", payload=original)

    changed = {"ticket_id": sample_ticket["id"], "actions": ["grant_admin"]}
    with pytest.raises(ApprovalPayloadChangedError):
        service.decide_approval(request["id"], "approve", approver_id="approver-1", approver_role="Approver", payload=changed)


def test_approval_reject_decision_is_saved(sample_ticket: Dict[str, Any]) -> None:
    """Reject decisions are normalized and persisted in the approval record."""

    payload = {"ticket_id": sample_ticket["id"], "actions": ["grant_vpn"]}
    service = ApprovalService(store={})
    request = service.create_approval_request(ticket_id=sample_ticket["id"], created_by_id="sender-1", payload=payload)

    result = service.decide_approval(request["id"], "reject", approver_id="approver-1", approver_role="Approver", payload=payload, notes="Policy violation")
    assert result["decision"] == "rejected"
    assert result["notes"] == "Policy violation"


@pytest.mark.parametrize("reviewer_role", ["approver", "admin"])
def test_stale_pending_hash_requires_review_before_decision(reviewer_role: str) -> None:
    """Refresh stale approvals, and reject a decision if the ticket changes after loading."""

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    sender = User(
        id="sender-1",
        username="sender",
        email="sender@example.test",
        role="sender",
        hashed_password="hash",
    )
    reviewer = User(
        id=f"{reviewer_role}-1",
        username=reviewer_role,
        email=f"{reviewer_role}@example.test",
        role=reviewer_role,
        hashed_password="hash",
    )
    ticket = Ticket(
        id="ticket-stale",
        title="Updated title",
        description="Current description",
        type="access_request",
        priority="high",
        status="PendingApproval",
        created_by=sender.id,
    )
    stale_payload = {
        "ticket_id": ticket.id,
        "title": "Old title",
        "type": ticket.type,
        "priority": ticket.priority,
        "description": ticket.description,
    }
    approval = Approval(
        id="approval-stale",
        ticket_id=ticket.id,
        approver_id=reviewer.id,
        payload_hash=calculate_payload_hash(stale_payload),
        decision="pending",
    )
    session.add_all([sender, reviewer, ticket, approval])
    session.commit()

    pending = asyncio.run(list_pending_approvals(session, reviewer))
    assert len(pending) == 1
    assert pending[0].payload_hash == calculate_payload_hash(pending[0].payload)

    ticket.title = "Changed after queue load"
    session.commit()
    with pytest.raises(HTTPException) as conflict:
        asyncio.run(
            decide_approval(
                approval.id,
                ApprovalDecision(decision="approve", payload_hash=pending[0].payload_hash),
                session,
                reviewer,
            )
        )
    assert conflict.value.status_code == 409
    session.refresh(approval)
    assert approval.payload_hash == calculate_payload_hash(
        {
            "ticket_id": ticket.id,
            "title": ticket.title,
            "type": ticket.type,
            "priority": ticket.priority,
            "description": ticket.description,
        }
    )

    refreshed = asyncio.run(list_pending_approvals(session, reviewer))[0]
    response = asyncio.run(
        decide_approval(
            approval.id,
            ApprovalDecision(decision="approve", payload_hash=refreshed.payload_hash),
            session,
            reviewer,
        )
    )
    assert response.decision == "approved"
    session.close()
    engine.dispose()
