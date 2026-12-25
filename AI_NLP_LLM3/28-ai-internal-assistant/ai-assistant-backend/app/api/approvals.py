from __future__ import annotations

import hmac
from datetime import datetime, timezone
from typing import Annotated, Any, List

from fastapi import APIRouter, Depends, HTTPException, status
from langgraph.types import Command
from sqlalchemy.orm import Session

from app.api.workflows import set_workflow_state
from app.core.database import get_db
from app.core.deps import require_role
from app.core.security import build_approval_payload, calculate_payload_hash
from app.models.approval import Approval
from app.models.ticket import Ticket
from app.models.user import User
from app.schemas.approval import ApprovalDecision, ApprovalResponse
from app.services.approval_service import (
    ApprovalAlreadyDecidedError,
    ApprovalNotFoundError,
    ApprovalPayloadChangedError,
    ApprovalPermissionError,
    ApprovalService,
)

router = APIRouter(prefix="/approvals", tags=["approvals"])


def _to_response(approval: Approval, ticket: Ticket) -> ApprovalResponse:
    return ApprovalResponse(
        id=approval.id,
        ticket_id=approval.ticket_id,
        approver_id=approval.approver_id,
        payload_hash=approval.payload_hash,
        decision=approval.decision,
        decided_at=approval.decided_at,
        notes=approval.notes,
        payload=build_approval_payload(ticket),
    )


@router.get("/pending", response_model=List[ApprovalResponse])
async def list_pending_approvals(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role(["approver", "admin"]))],
) -> List[ApprovalResponse]:
    """Liệt kê các yêu cầu cần phê duyệt đang chờ người phê duyệt được ủy quyền."""

    rows = (
        db.query(Approval, Ticket)
        .join(Ticket, Ticket.id == Approval.ticket_id)
        .filter(Approval.decision == "pending", Ticket.is_deleted.is_(False))
        .all()
    )

    # A ticket may have been edited after its approval request was created.
    # Refresh the pending hash so the queue presents the exact payload currently shown.
    hashes_refreshed = False
    for approval, ticket in rows:
        current_hash = calculate_payload_hash(build_approval_payload(ticket))
        if not hmac.compare_digest(approval.payload_hash, current_hash):
            approval.payload_hash = current_hash
            hashes_refreshed = True
    if hashes_refreshed:
        db.commit()

    return [_to_response(approval, ticket) for approval, ticket in rows]


@router.post("/{approval_id}/decide", response_model=ApprovalResponse)
async def decide_approval(
    approval_id: str,
    decision: ApprovalDecision,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role(["approver", "admin"]))],
) -> ApprovalResponse:
    """Phê duyệt hoặc từ chối sau khi xác thực RBAC và hash payload."""

    approval = db.query(Approval).filter(Approval.id == approval_id).first()
    if approval is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Yêu cầu phê duyệt không tồn tại")

    ticket = db.query(Ticket).filter(Ticket.id == approval.ticket_id).first()
    if ticket is None or ticket.is_deleted:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket của yêu cầu phê duyệt không tồn tại")

    if approval.decision != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "Yêu cầu phê duyệt đã được xử lý")

    if not hmac.compare_digest(decision.payload_hash, approval.payload_hash):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Yêu cầu phê duyệt đã được cập nhật. Tải lại danh sách và kiểm tra nội dung mới trước khi quyết định.",
        )

    current_payload_hash = calculate_payload_hash(build_approval_payload(ticket))
    if not hmac.compare_digest(approval.payload_hash, current_payload_hash):
        # Ticket changed after the approver loaded the queue. Rebase the still-pending
        # request and require the approver to review the latest version before deciding.
        approval.payload_hash = current_payload_hash
        db.commit()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Nội dung ticket đã thay đổi. Yêu cầu vẫn đang chờ; hãy tải lại và xem phiên bản mới.",
        )

    service = ApprovalService(db)

    try:
        service.decide_approval(
            approval_id=approval_id,
            decision=decision.decision,
            approver_id=current_user.id,
            approver_role=current_user.role,
            payload=build_approval_payload(ticket),
            notes=decision.notes,
            created_by_id=ticket.created_by,
        )
    except ApprovalAlreadyDecidedError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    except ApprovalNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Yêu cầu phê duyệt không tồn tại")
    except ApprovalPermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc))
    except ApprovalPayloadChangedError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))

    # Resume the interrupted approval node for both approval and rejection.
    try:
        from app.graph.graph import graph

        ticket_id = ticket.id
        config = {"configurable": {"thread_id": ticket_id}}
        snapshot = graph.get_state(config)
        if snapshot and snapshot.next:
            result_state = graph.invoke(
                Command(resume={
                    "status": approval.decision,
                    "approver_id": current_user.id,
                    "notes": decision.notes,
                }),
                config=config,
            )
            set_workflow_state(ticket_id, dict(result_state))
            workflow_status = result_state.get("status")
            if workflow_status:
                ticket.status = workflow_status
                ticket.updated_at = datetime.now(timezone.utc)
                db.commit()
    except Exception as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            f"Quyết định đã được lưu nhưng không thể tiếp tục workflow: {exc}",
        )

    return _to_response(approval, ticket)
