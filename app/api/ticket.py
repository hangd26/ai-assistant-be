from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.workflows import ensure_pending_approval, resume_workflow, set_workflow_state, start_workflow
from app.core.database import get_db
from app.core.deps import require_role
from app.core.security import build_approval_payload, calculate_payload_hash
from app.models.ticket import Ticket
from app.models.user import User
from app.models.approval import Approval
from app.schemas.ticket import TicketCreate, TicketList, TicketResponse, TicketUpdate
from app.schemas.workflow import ResumeRequest, WorkflowStateResponse
from app.services.ticket_service import (
    TicketNotFoundError,
    TicketPermissionError,
    TicketService,
)

router = APIRouter(prefix="/tickets", tags=["tickets"])

HANOI_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

class AssignRequest(BaseModel):
    assigned_to: str


@router.patch("/{ticket_id}/assign")
async def assign_ticket(
    ticket_id: str,
    body: AssignRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role(["support", "admin"]))],
) -> dict:
    """Phân công ticket cho support hoặc admin."""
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
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Ticket {ticket_id} not found")

    assignee = db.query(User).filter(User.id == body.assigned_to).first()
    if assignee is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Người được phân công không tìm thấy")
    if assignee.role not in {"support", "admin"}:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Vé phải được phân công cho vai trò support hoặc admin",
        )

    ticket.assigned_to = assignee.id
    db.commit()
    return {"ok": True, "assigned_to": body.assigned_to}


@router.post("", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
async def create_ticket(
    payload: TicketCreate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role(["sender", "support", "admin"]))],
) -> TicketResponse:
    """Tạo một vé, sau đó bắt đầu workflow LangGraph."""
    ticket = TicketService(db=db).create_ticket(
        payload, user_id=current_user.id, role=current_user.role
    )
    sender_selected_type = payload.type.value if payload.type else None
    input_query = payload.input_query or "\n".join(
        value for value in (ticket["title"], ticket["description"]) if value
    )

    state = {
        "ticket_id": ticket["id"],
        "status": "New",
        "extracted_data": {
            "title": ticket["title"],
            "description": ticket["description"],
            "input_query": input_query,
            "sender_selected_type": sender_selected_type,
            "ticket_type": sender_selected_type,
            "requested_by": ticket["created_by"],
        },
        "current_user_role": current_user.role,
        "current_user_id": current_user.id,
        "created_by_id": current_user.id,
    }
    workflow_state = set_workflow_state(ticket["id"], start_workflow(ticket["id"], state))
    workflow_status = workflow_state.get("status")
    ticket_row = db.query(Ticket).filter(Ticket.id == ticket["id"]).first()
    if ticket_row is not None:
        workflow_type = workflow_state.get("ticket_type") or (
            workflow_state.get("extracted_data") or {}
        ).get("ticket_type")
        workflow_priority = workflow_state.get("priority") or (
            workflow_state.get("extracted_data") or {}
        ).get("priority")
        classified_type = sender_selected_type or workflow_type
        changed = False
        if workflow_status:
            ticket_row.status = workflow_status
            ticket_row.updated_at = datetime.now(HANOI_TZ)
            changed = True
        if classified_type:
            ticket_row.type = classified_type
            ticket["type"] = classified_type
            changed = True
        if workflow_priority:
            ticket_row.priority = workflow_priority
            ticket["priority"] = workflow_priority
            changed = True
        if changed:
            db.commit()
        if workflow_status == "PendingApproval":
            try:
                ensure_pending_approval(db, ticket_row)
            except ValueError as exc:
                raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
        if workflow_status:
            ticket["status"] = workflow_status
            ticket["updated_at"] = ticket_row.updated_at

    try:
        return TicketResponse.model_validate(ticket)
    except Exception as exc:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            f"Invalid ticket response: {exc}",
        )


@router.get("", response_model=TicketList)
async def list_tickets(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role(["sender", "support", "approver", "admin"]))],
    ticket_status: Optional[str] = Query(default=None, alias="status"),
    priority: Optional[str] = Query(default=None),
    assigned_to: Optional[str] = Query(default=None),
) -> TicketList:
    """Lọc các vé theo vai trò và phân quyền."""
    items = TicketService(db=db).list_tickets(
        user_id=current_user.id,
        role=current_user.role,
        status=ticket_status,
        priority=priority,
        assigned_to=assigned_to,
    )
    responses = [TicketResponse.model_validate(item) for item in items]
    return TicketList(items=responses, total=len(responses))


@router.get("/{ticket_id}", response_model=TicketResponse)
async def get_ticket(
    ticket_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role(["sender", "support", "approver", "admin"]))],
) -> TicketResponse:
    """Tìm một vé nếu người gọi có quyền xem."""
    try:
        ticket = TicketService(db=db).get_ticket(
            ticket_id, user_id=current_user.id, role=current_user.role
        )
    except TicketNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    except TicketPermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc))

    return TicketResponse.model_validate(ticket)


@router.post("/{ticket_id}/resume", response_model=WorkflowStateResponse)
async def resume_ticket(
    ticket_id: str,
    request: ResumeRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role(["sender", "support", "approver", "admin"]))],
) -> WorkflowStateResponse:
    """Tiếp tục workflow của ticket và phê duyệt nếu không cần thiết."""
    return await resume_workflow(ticket_id, request, db, current_user)


@router.patch("/{ticket_id}", response_model=TicketResponse)
async def edit_ticket(
    ticket_id: str,
    payload: TicketUpdate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role(["support", "admin"]))],
) -> TicketResponse:
    """Support/Admin chỉnh sửa nội dung ticket, không thay đổi trạng thái workflow."""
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
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Ticket {ticket_id} không tồn tại")

    changes = payload.model_dump(exclude_unset=True)
    editable_fields = {"title", "description", "type", "priority"}
    if not changes or not set(changes).issubset(editable_fields):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Không có trường ticket hợp lệ để cập nhật.")

    for field, value in changes.items():
        setattr(ticket, field, value)

    pending_approval = (
        db.query(Approval)
        .filter(Approval.ticket_id == ticket_id, Approval.decision == "pending")
        .first()
    )
    if pending_approval is not None:
        pending_approval.payload_hash = calculate_payload_hash(build_approval_payload(ticket))

    db.commit()
    db.refresh(ticket)
    return TicketResponse.model_validate(ticket)


@router.delete("/{ticket_id}", status_code=status.HTTP_200_OK)
async def delete_ticket(
    ticket_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role(["admin"]))],
) -> dict[str, bool]:
    """Soft-delete an active ticket so it disappears from every account but audit is retained."""
    try:
        TicketService(db=db).delete_ticket(
            ticket_id, user_id=current_user.id, role=current_user.role
        )
    except TicketNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    except TicketPermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc))
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    return {"ok": True}
