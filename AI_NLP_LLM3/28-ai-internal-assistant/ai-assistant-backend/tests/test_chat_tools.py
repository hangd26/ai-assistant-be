from __future__ import annotations

import json

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core.security import build_approval_payload, calculate_payload_hash
from app.models import Approval, Ticket, User
from app.tools import chat_tools


def test_chat_assignment_tool_returns_only_current_users_tickets(monkeypatch) -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = session_factory()
    current_user = User(
        id="support-current",
        username="support-current",
        email="support-current@example.test",
        role="support",
        hashed_password="hash",
    )
    other_user = User(
        id="support-other",
        username="support-other",
        email="support-other@example.test",
        role="support",
        hashed_password="hash",
    )
    db.add_all([current_user, other_user])
    db.flush()
    db.add_all(
        [
            Ticket(
                id="assigned-to-current",
                title="My assigned ticket",
                description="A private assignment",
                type="software_support",
                priority="high",
                status="Triage",
                created_by=current_user.id,
                assigned_to=current_user.id,
            ),
            Ticket(
                id="assigned-to-other",
                title="Another user's ticket",
                description="Must not be returned",
                type="software_support",
                priority="medium",
                status="Triage",
                created_by=other_user.id,
                assigned_to=other_user.id,
            ),
        ]
    )
    db.commit()
    db.close()
    monkeypatch.setattr(chat_tools, "SessionLocal", session_factory)

    tools = chat_tools.build_chat_tools(
        {"current_user_id": current_user.id, "current_user_role": "support"}
    )
    assert any(tool.name == "tool_read_policy" for tool in tools)
    assignment_tool = next(tool for tool in tools if tool.name == "tool_get_my_assignments")
    result = json.loads(assignment_tool.invoke({}))

    assert result["count"] == 1
    assert [item["ticket_id"] for item in result["assignments"]] == ["assigned-to-current"]
    engine.dispose()


def test_chat_created_ticket_persists_ai_classified_priority(monkeypatch) -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = session_factory()
    sender = User(
        id="chat-priority-sender",
        username="chat-priority-sender",
        email="chat-priority-sender@example.test",
        role="sender",
        hashed_password="hash",
    )
    db.add(sender)
    db.commit()
    db.close()

    monkeypatch.setattr(chat_tools, "SessionLocal", session_factory)
    monkeypatch.setattr(
        chat_tools,
        "start_workflow",
        lambda *_args: {
            "status": "NeedInfo",
            "ticket_type": "device_request",
            "priority": "urgent",
            "missing_fields": ["device_model"],
        },
    )

    tools = chat_tools.build_chat_tools(
        {"current_user_id": sender.id, "current_user_role": "sender"}
    )
    create_tool = next(item for item in tools if item.name == "tool_create_ticket")
    result = json.loads(create_tool.invoke({"message": "Production laptop outage affecting work"}))
    ticket_id = result["ticket"]["id"]

    db = session_factory()
    saved_ticket = db.query(Ticket).filter(Ticket.id == ticket_id).one()
    assert result["ticket"]["priority"] == "urgent"
    assert saved_ticket.priority == "urgent"
    assert saved_ticket.type == "device_request"
    db.close()
    engine.dispose()


def test_chat_submission_creates_approval_for_pending_ticket() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    sender = User(
        id="chat-sender",
        username="chat-sender",
        email="chat-sender@example.test",
        role="sender",
        hashed_password="hash",
    )
    approver = User(
        id="chat-approver",
        username="chat-approver",
        email="chat-approver@example.test",
        role="approver",
        hashed_password="hash",
    )
    ticket = Ticket(
        id="chat-pending-ticket",
        title="Pending from AI",
        description="Description long enough",
        type="device_request",
        priority="medium",
        status="PendingApproval",
        created_by=sender.id,
    )
    db.add_all([sender, approver, ticket])
    db.commit()

    chat_tools._submit_for_approval(db, ticket.id)

    approval = db.query(Approval).filter(Approval.ticket_id == ticket.id).one()
    assert approval.decision == "pending"
    assert approval.approver_id == approver.id
    db.close()
    engine.dispose()


def test_chat_approve_tool_persists_decision_and_resumes_workflow(monkeypatch) -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = session_factory()
    sender = User(
        id="chat-approve-sender",
        username="chat-approve-sender",
        email="chat-approve-sender@example.test",
        role="sender",
        hashed_password="hash",
    )
    approver = User(
        id="chat-approve-user",
        username="chat-approve-user",
        email="chat-approve-user@example.test",
        role="approver",
        hashed_password="hash",
    )
    ticket = Ticket(
        id="chat-approve-ticket",
        title="Pending approval",
        description="A request awaiting approval",
        type="device_request",
        priority="medium",
        status="PendingApproval",
        created_by=sender.id,
    )
    db.add_all([sender, approver, ticket])
    db.flush()
    approval = Approval(
        id="chat-approve-record",
        ticket_id=ticket.id,
        approver_id=approver.id,
        payload_hash=calculate_payload_hash(build_approval_payload(ticket)),
        decision="pending",
    )
    db.add(approval)
    db.commit()
    db.close()

    monkeypatch.setattr(chat_tools, "SessionLocal", session_factory)
    monkeypatch.setattr(
        chat_tools,
        "resume_workflow",
        lambda *_args, **_kwargs: {
            "status": "Closed",
            "execution_result": {"ok": True},
        },
    )

    tools = chat_tools.build_chat_tools(
        {"current_user_id": approver.id, "current_user_role": "approver"}
    )
    approve_tool = next(item for item in tools if item.name == "tool_approve_ticket")
    result = json.loads(
        approve_tool.invoke({"ticket_id": ticket.id, "notes": "Approved in chat"})
    )

    assert result["decision"] == "approved"
    assert result["workflow_status"] == "Closed"

    db = session_factory()
    updated_approval = db.query(Approval).filter(Approval.id == approval.id).one()
    updated_ticket = db.query(Ticket).filter(Ticket.id == ticket.id).one()
    assert updated_approval.decision == "approved"
    assert updated_approval.approver_id == approver.id
    assert updated_approval.notes == "Approved in chat"
    assert updated_ticket.status == "Closed"
    db.close()
    engine.dispose()
