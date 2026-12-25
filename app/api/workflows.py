from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from typing import Annotated, Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_role
from app.core.security import build_approval_payload, calculate_payload_hash
from app.models.approval import Approval
from app.models.ticket import Ticket
from app.models.user import User
from app.schemas.workflow import ResumeRequest, WorkflowStateResponse
from app.services.ticket_service import TicketNotFoundError, TicketPermissionError, TicketService

router = APIRouter(prefix="/workflows", tags=["workflows"])

# In-memory store tạm thời (sẽ thay bằng checkpointer sau)
_WORKFLOW_STATES: Dict[str, Dict[str, Any]] = {}

HANOI_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

def set_workflow_state(ticket_id: str, state: Dict[str, Any]) -> Dict[str, Any]:
    """Lưu trạng thái workflow tạm thời trong bộ nhớ."""
    
    current = _WORKFLOW_STATES.setdefault(ticket_id, {})
    current.update(state)
    current.setdefault("ticket_id", ticket_id)
    current.setdefault("status", "New")
    return current


def get_workflow_state(ticket_id: str) -> Dict[str, Any]:
    return _WORKFLOW_STATES.setdefault(
        ticket_id, {"ticket_id": ticket_id, "status": "New"}
    )

def ensure_pending_approval(db: Session, ticket: Ticket) -> str:
    """Create or refresh the approval record for a ticket entering PendingApproval."""
    pending_approver = (
        db.query(User).filter(User.role == "approver").first()
        or db.query(User).filter(User.role == "admin").first()
    )
    if pending_approver is None:
        raise ValueError("Không tìm thấy tài khoản approver hoặc admin.")

    payload_hash = calculate_payload_hash(build_approval_payload(ticket))
    existing = db.query(Approval).filter(Approval.ticket_id == ticket.id).first()
    if existing:
        existing.payload_hash = payload_hash
        existing.decision = "pending"
        existing.approver_id = pending_approver.id
    else:
        db.add(
            Approval(
                id=f"appr-{ticket.id}",
                ticket_id=ticket.id,
                payload_hash=payload_hash,
                decision="pending",
                approver_id=pending_approver.id,
            )
        )

    ticket.status = "PendingApproval"
    ticket.updated_at = datetime.now(HANOI_TZ)
    db.commit()
    set_workflow_state(
        ticket.id,
        {
            "status": "PendingApproval",
            "approval_status": "pending",
            "approved_payload_hash": payload_hash,
        },
    )
    return payload_hash


@router.post("/{ticket_id}/submit-for-approval")
def submit_for_approval(
    ticket_id: str,
    current_user: Annotated[User, Depends(require_role(["support", "admin"]))],
    db: Annotated[Session, Depends(get_db)],
) -> Dict[str, Any]:
    """Chuyển ticket sang PendingApproval và tạo bản ghi Approval."""
    try:
        TicketService(db=db).get_ticket(
            ticket_id, user_id=current_user.id, role=current_user.role
        )
    except TicketNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    except TicketPermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc))

    ticket = (
        db.query(Ticket)
        .filter(Ticket.id == ticket_id, Ticket.is_deleted.is_(False))
        .first()
    )
    if not ticket:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")

    if ticket.status not in {"Planned", "NeedInfo", "Triage"}:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Không thể gửi ticket ở trạng thái '{ticket.status}' để phê duyệt",
        )


    try:
        payload_hash = ensure_pending_approval(db, ticket)
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    return {
        "message": "Yêu cầu đã được gửi để phê duyệt",
        "ticket_id": ticket_id,
        "status": "PendingApproval",
        "payload_hash": payload_hash,
    }


@router.get("/{ticket_id}/state", response_model=WorkflowStateResponse)
async def get_state(
    ticket_id: str,
    current_user: Annotated[User, Depends(require_role(["sender", "support", "approver", "admin"]))],
    db: Annotated[Session, Depends(get_db)],
) -> WorkflowStateResponse:
    try:
        ticket_data = TicketService(db=db).get_ticket(
            ticket_id, user_id=current_user.id, role=current_user.role
        )
    except TicketNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    except TicketPermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc))

    state = get_workflow_state(ticket_id)
    return WorkflowStateResponse(
        ticket_id=ticket_id,
        status=ticket_data.get("status", state.get("status", "New")),
        priority=state.get("priority"),
        ticket_type=state.get("ticket_type"),
        missing_fields=state.get("missing_fields", []),
        planned_actions=state.get("planned_actions", []),
        approval_status=state.get("approval_status"),
        approver_id=state.get("approver_id"),
        approved_payload_hash=state.get("approved_payload_hash"),
        idempotency_key=state.get("idempotency_key"),
    )


@router.get("/{ticket_id}/diagram")
async def get_workflow_diagram(
    ticket_id: str,
    current_user: Annotated[User, Depends(require_role(["sender", "support", "approver", "admin"]))],
    db: Annotated[Session, Depends(get_db)],
) -> Dict[str, Any]:
    try:
        ticket_data = TicketService(db=db).get_ticket(
            ticket_id, user_id=current_user.id, role=current_user.role
        )
    except TicketNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    except TicketPermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc))

    
    current = ticket_data.get("status", "New")

    nodes = [
        {"id": "New", 
         "label": "New", 
         "status": "current" if current == "New" else "completed"},
        
        {"id": "Triage", 
         "label": "Triage", 
         "status": "current" if current == "Triage" else "pending"},
        
        {"id": "NeedInfo", 
         "label": "Need Info", 
         "status": "current" if current == "NeedInfo" else "pending"},
        
        {"id": "Plan", 
         "label": "Plan", 
         "status": "current" if current == "Planned" else "pending"},
        
        {"id": "PendingApproval", 
         "label": "Pending Approval", 
         "status": "current" if current == "PendingApproval" else "pending"},
        
        {"id": "Rejected", 
         "label": "Rejected", 
         "status": "current" if current == "Rejected" else "pending"},
        
        {"id": "Executed", 
         "label": "Executed", 
         "status": "current" if current == "Executed" else "pending"},
        
        {"id": "Closed", 
         "label": "Closed", 
         "status": "current" if current == "Closed" else "pending"},
    ]

    edges = [
        {"from": "New", "to": "Triage"},
        {"from": "Triage", "to": "NeedInfo"},
        {"from": "Triage", "to": "Plan"},
        {"from": "NeedInfo", "to": "Triage"},
        {"from": "Plan", "to": "PendingApproval"},
        {"from": "PendingApproval", "to": "Executed"},
        {"from": "PendingApproval", "to": "Rejected"},
        {"from": "Executed", "to": "Closed"},
        {"from": "Rejected", "to": "Closed"},
    ]

    return {
        "ticket_id": ticket_id,
        "nodes": nodes,
        "edges": edges,
        "current_status": current,
    }


@router.post("/{ticket_id}/resume", response_model=WorkflowStateResponse)
async def resume_workflow(
    ticket_id: str,
    request: ResumeRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role(["support", "approver", "admin"]))],
) -> WorkflowStateResponse:
    try:
        TicketService(db=db).get_ticket(
            ticket_id, user_id=current_user.id, role=current_user.role
        )
    except TicketNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    except TicketPermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc))

    state = get_workflow_state(ticket_id)
    state_updates = dict(request.state_updates or {})
    extracted_updates = state_updates.get("extracted_data")
    if isinstance(extracted_updates, dict):
        state_updates["extracted_data"] = {
            **(state.get("extracted_data") or {}),
            **extracted_updates,
        }
    state.update(state_updates)
    if request.approval_status:
        state["approval_status"] = request.approval_status

    try:
        from app.graph.graph import graph

        result = graph.invoke(state, config={"configurable": {"thread_id": ticket_id}})
        state = set_workflow_state(ticket_id, dict(result))
        
        ticket = (
                db.query(Ticket)
                .filter(Ticket.id == ticket_id, Ticket.is_deleted.is_(False))
                .first()
                )
        if ticket is None:
                    raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
        
        new_status = state.get("status")
        if new_status and new_status != ticket.status:
                    ticket.status = new_status
                    ticket.updated_at = datetime.now(HANOI_TZ)
        
        
        if state.get("approval_status") in {"approved", "rejected"}:
                    from app.models.approval import Approval
                    approval = db.query(Approval).filter(Approval.ticket_id == ticket_id).first()
                    if approval:
                        approval.decision = state["approval_status"]
                        approval.decided_at = datetime.now(HANOI_TZ)
                        if state.get("approval_notes"):
                            approval.notes = state["approval_notes"]
        
        classified_type = state.get("ticket_type") or (state.get("extracted_data") or {}).get("ticket_type")
        if classified_type and classified_type != ticket.type:
                    ticket.type = classified_type
        db.commit()
        
    except Exception as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            f"Workflow resume failed: {exc}",
        )

    ticket = (
        db.query(Ticket)
        .filter(Ticket.id == ticket_id, Ticket.is_deleted.is_(False))
        .first()
    )
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
    if state.get("status"):
        ticket.status = state["status"]
        ticket.updated_at = datetime.now(HANOI_TZ)
    classified_type = state.get("ticket_type") or (
        state.get("extracted_data") or {}
    ).get("ticket_type")
    if classified_type:
        ticket.type = classified_type
        ticket.updated_at = datetime.now(HANOI_TZ)
    if state.get("status") or classified_type:
        db.commit()

    return WorkflowStateResponse(
        ticket_id=ticket_id,
        status=state.get("status", "New"),
        priority=state.get("priority"),
        ticket_type=state.get("ticket_type"),
        missing_fields=state.get("missing_fields", []),
        planned_actions=state.get("planned_actions", []),
        approval_status=state.get("approval_status"),
        approver_id=state.get("approver_id"),
        approved_payload_hash=state.get("approved_payload_hash"),
        idempotency_key=state.get("idempotency_key"),
    )


def start_workflow(ticket_id: str, initial_state: Dict[str, Any]) -> Dict[str, Any]:
    """Khởi động workflow và lưu checkpoint tạm thời."""
    try:
        from app.graph.graph import graph

        result = graph.invoke(
            initial_state, config={"configurable": {"thread_id": ticket_id}}
        )
        
        return set_workflow_state(ticket_id, dict(result))    
    except Exception:
        initial_state["status"] = initial_state.get("status", "New")
        return set_workflow_state(ticket_id, initial_state)
