from __future__ import annotations

import asyncio
import importlib

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.ticket import create_ticket
from app.api.workflows import (
    ensure_pending_approval,
    get_workflow_diagram,
    resume_workflow,
    set_workflow_state,
)
from app.core.database import Base
from app.models import Approval, Ticket, User
from app.schemas.ticket import TicketCreate
from app.schemas.workflow import ResumeRequest


def test_resumed_graph_status_is_persisted_and_used_by_diagram(monkeypatch) -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    admin = User(
        id="admin-workflow",
        username="admin-workflow",
        email="admin-workflow@example.test",
        role="admin",
        hashed_password="hash",
    )
    sender = User(
        id="sender-workflow",
        username="sender-workflow",
        email="sender-workflow@example.test",
        role="sender",
        hashed_password="hash",
    )
    ticket = Ticket(
        id="ticket-workflow",
        title="Workflow ticket",
        description="Description long enough",
        type="software_support",
        priority="medium",
        status="PendingApproval",
        created_by=sender.id,
    )
    db.add_all([admin, sender, ticket])
    db.commit()
    set_workflow_state(
        ticket.id,
        {
            "status": "NeedInfo",
            "missing_fields": ["asset_name"],
            "extracted_data": {
                "input_query": "Original request",
                "sender_selected_type": "device_request",
            },
        },
    )

    class FakeGraph:
        received_state = None

        def invoke(self, state, *, config):
            self.received_state = state
            return {**state, "status": "Executed"}

    graph_module = importlib.import_module("app.graph.graph")
    fake_graph = FakeGraph()
    monkeypatch.setattr(graph_module, "graph", fake_graph)

    result = asyncio.run(
        resume_workflow(
            ticket.id,
            ResumeRequest(
                state_updates={
                    "missing_fields": [],
                    "extracted_data": {"input_query": "Original request with asset name: MacBook"},
                }
            ),
            db,
            admin,
        )
    )
    db.refresh(ticket)
    diagram = asyncio.run(get_workflow_diagram(ticket.id, admin, db))

    assert result.status == "Executed"
    assert ticket.status == "Executed"
    assert diagram["current_status"] == "Executed"
    assert fake_graph.received_state["extracted_data"]["input_query"] == "Original request with asset name: MacBook"
    assert fake_graph.received_state["extracted_data"]["sender_selected_type"] == "device_request"
    db.close()
    engine.dispose()


def test_ai_created_pending_ticket_gets_approval_record() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    sender = User(
        id="sender-pending",
        username="sender-pending",
        email="sender-pending@example.test",
        role="sender",
        hashed_password="hash",
    )
    approver = User(
        id="approver-pending",
        username="approver-pending",
        email="approver-pending@example.test",
        role="approver",
        hashed_password="hash",
    )
    ticket = Ticket(
        id="ticket-needs-approval",
        title="Needs approval",
        description="Description long enough",
        type="device_request",
        priority="high",
        status="Planned",
        created_by=sender.id,
    )
    db.add_all([sender, approver, ticket])
    db.commit()

    payload_hash = ensure_pending_approval(db, ticket)
    approval = db.query(Approval).filter(Approval.ticket_id == ticket.id).one()

    assert ticket.status == "PendingApproval"
    assert approval.decision == "pending"
    assert approval.approver_id == approver.id
    assert approval.payload_hash == payload_hash
    db.close()
    engine.dispose()


def test_create_ticket_persists_ai_workflow_status(monkeypatch) -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    sender = User(
        id="sender-create",
        username="sender-create",
        email="sender-create@example.test",
        role="sender",
        hashed_password="hash",
    )
    db.add(sender)
    db.commit()

    import app.api.ticket as ticket_api

    monkeypatch.setattr(
        ticket_api,
        "start_workflow",
        lambda *_args: {
            "status": "Planned",
            "ticket_type": "device_request",
            "priority": "urgent",
        },
    )
    response = asyncio.run(
        create_ticket(
            TicketCreate(
                title="Workflow status test",
                description="A sufficiently detailed ticket description",
            ),
            db,
            sender,
        )
    )
    stored_ticket = db.query(Ticket).filter(Ticket.id == response.id).one()

    assert response.status == "Planned"
    assert stored_ticket.status == "Planned"
    assert response.type == "device_request"
    assert stored_ticket.type == "device_request"
    assert response.priority == "urgent"
    assert stored_ticket.priority == "urgent"
    db.close()
    engine.dispose()
