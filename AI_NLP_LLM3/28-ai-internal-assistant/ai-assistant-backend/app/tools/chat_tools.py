from __future__ import annotations

import json
from datetime import datetime, timezone
from unittest import result
from zoneinfo import ZoneInfo

from typing import Any, Dict, List, Optional

from langchain_core.tools import tool

from app.core.database import SessionLocal
from app.graph.graph import start_workflow, resume_workflow, get_workflow_snapshot
from app.models.ticket import Ticket
from app.schemas.ticket import TicketCreate
from app.services.ticket_service import TicketService
from app.tools.draft_tool import draft_action
from app.tools.policy_tool import read_policy
from app.tools.pending_approval_tool import list_pending_approvals

HANOI_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

def _persist_ticket_state(
    ticket_id: str,
    *,
    status: Optional[str] = None,
    description: Optional[str] = None,
) -> None:
    """Persist AI workflow thay đổi nên tất cả các ticket đều được nhìn thấy cùng 1 trạng thái."""
    if not status and description is None:
        return

    db = SessionLocal()
    try:
        ticket = (
            db.query(Ticket)
            .filter(Ticket.id == ticket_id, Ticket.is_deleted.is_(False))
            .first()
        )
        if ticket is None:
            return
        if status:
            ticket.status = status
        if description is not None:
            ticket.description = description
        ticket.updated_at = datetime.now(HANOI_TZ)
        db.commit()
    finally:
        db.close()



def _submit_for_approval(db, ticket_id: str) -> None:
    from app.models.approval import Approval
    from app.models.ticket import Ticket
    from app.models.user import User
    from app.core.security import calculate_payload_hash
    import uuid

    ticket = db.query(Ticket).filter(Ticket.id == ticket_id, Ticket.is_deleted.is_(False)).first()
    if not ticket:
        return

    existing = db.query(Approval).filter(Approval.ticket_id == ticket_id).first()
    if existing and existing.decision == "pending" and ticket.status == "PendingApproval":
        return  # already pending

    payload = {
        "ticket_id": ticket.id,
        "title": ticket.title,
        "type": ticket.type,
        "priority": ticket.priority,
        "description": ticket.description,
    }
    payload_hash = calculate_payload_hash(payload)

    approver = (
        db.query(User).filter(User.role == "approver").first()
        or db.query(User).filter(User.role == "admin").first()
    )
    if not approver:
        return

    if existing:
        existing.payload_hash = payload_hash
        existing.decision = "pending"
        existing.approver_id = approver.id
        existing.notes = None
    else:
        db.add(Approval(
            id=str(uuid.uuid4()),
            ticket_id=ticket_id,
            approver_id=approver.id,
            payload_hash=payload_hash,
            decision="pending",
        ))
    ticket.status = "PendingApproval"
    ticket.updated_at = datetime.now(HANOI_TZ)
    db.commit()


def build_chat_tools(state: Dict[str, Any]):
    """Tạo các LangChain tools có user context từ phiên chat hiện tại."""

    user_id = state.get("current_user_id") or "unknown"
    user_role = state.get("current_user_role") or "sender"

    @tool("tool_read_policy")
    def tool_read_policy(keyword: str = "") -> str:
        """Tìm chính sách nội bộ. Keyword rỗng hoặc chung → trả toàn bộ policies từ DB."""
        db = SessionLocal()
        try:
            from app.models.policy import Policy
            kw = (keyword or "").strip()
            general = {"", "chính sách", "policy", "policies", "danh sách", "tất cả", "all", "12", "mười hai"}
            query = db.query(Policy)
            if kw and kw.lower() not in general:
                like = f"%{kw}%"
                from sqlalchemy import or_
                query = query.filter(
                    or_(
                        Policy.title.ilike(like),
                        Policy.content.ilike(like),
                        Policy.category.ilike(like),
                    )
                )
            rows = query.order_by(Policy.category, Policy.title).all()
            
            if not rows and kw:
                rows = db.query(Policy).order_by(Policy.category, Policy.title).all()
            result = {
                "source": "database",
                "count": len(rows),
                "policies": [
                    {"id": p.id, "category": p.category, "title": p.title, "content": p.content}
                    for p in rows
                ],
            }
            if not rows:
                result["note"] = "DB chưa có policy. Chạy: python scripts/seed_loader.py"
            return json.dumps(result, ensure_ascii=False, default=str)
        except Exception as exc:
            return json.dumps({"error": str(exc), "policies": []}, ensure_ascii=False)
        finally:
            db.close()



    @tool("tool_create_ticket")
    def tool_create_ticket(message: str) -> str:
        """Tạo ticket và khởi động workflow. Nếu đủ thông tin sẽ tự động submit sang approver."""
        db = SessionLocal()
        try:
            payload = TicketCreate(input_query=message)
            ticket = TicketService(db=db).create_ticket(
                payload,
                user_id=user_id,
                role=user_role,
            )
            workflow_state = start_workflow(
                ticket["id"],
                {
                    "ticket_id": ticket["id"],
                    "status": "New",
                    "current_user_role": user_role,
                    "current_user_id": user_id,
                    "created_by_id": user_id,
                    "extracted_data": {
                        "title": ticket["title"],
                        "description": ticket["description"],
                        "input_query": ticket.get("input_query") or message,
                        "requested_by": user_id,
                    },
                },
            )
            persisted_ticket = (
                db.query(Ticket)
                .filter(Ticket.id == ticket["id"], Ticket.is_deleted.is_(False))
                .first()
            )
            if persisted_ticket is not None:
                classified_type = workflow_state.get("ticket_type") or (
                    workflow_state.get("extracted_data") or {}
                ).get("ticket_type")
                classified_priority = workflow_state.get("priority") or (
                    workflow_state.get("extracted_data") or {}
                ).get("priority")
                if workflow_state.get("status"):
                    persisted_ticket.status = workflow_state["status"]
                if classified_type:
                    persisted_ticket.type = classified_type
                    ticket["type"] = classified_type
                if classified_priority:
                    persisted_ticket.priority = classified_priority
                    ticket["priority"] = classified_priority
                if workflow_state.get("status") or classified_type or classified_priority:
                    persisted_ticket.updated_at = datetime.now(HANOI_TZ)
                db.commit()
            missing = []
            wf_status = None
            if isinstance(workflow_state, dict):
                missing = workflow_state.get("missing_fields") or []
                wf_status = workflow_state.get("status")

            submitted = False
            
            if not missing and wf_status in {"Planned", "PendingApproval", None}:
                try:
                    _submit_for_approval(db, ticket["id"])
                    submitted = True
                except Exception:
                    submitted = False

            result = {
                "ticket": ticket,
                "workflow_status": wf_status,
                "missing_fields": missing,
                "need_info_question": workflow_state.get("need_info_question") if isinstance(workflow_state, dict) else None,
                "submitted_for_approval": submitted,
                "next_step": (
                    "Hãy hỏi user bổ sung thông tin còn thiếu, sau đó gọi tool_update_ticket_info."
                    if missing
                    else ("Đã gửi ticket sang approver để duyệt." if submitted else "Có thể gọi tool_draft_action.")
                ),
            }
            return json.dumps(result, ensure_ascii=False, default=str)
        except Exception as exc:
            return json.dumps({"error": str(exc)}, ensure_ascii=False)
        finally:
            db.close()

    @tool("tool_update_ticket_info")
    def tool_update_ticket_info(ticket_id: str, additional_info: str) -> str:
        """Cập nhật thông tin bổ sung cho ticket đang ở trạng thái NeedInfo và resume workflow.

        Args:
            ticket_id: ID của ticket cần cập nhật.
            additional_info: Thông tin user vừa cung cấp (ví dụ: tên thiết bị, lý do, hệ thống...).
        """
        if not additional_info or not additional_info.strip():
            return json.dumps(
                {"error": "Thông tin bổ sung không được để trống.", "ticket_id": ticket_id},
                ensure_ascii=False,
            )

        try:
        
            snapshot = get_workflow_snapshot(ticket_id)
            extracted = dict(snapshot.get("extracted_data") or {})

            prev_desc = extracted.get("description") or extracted.get("input_query") or ""
            new_desc = f"{prev_desc}\n\nThông tin bổ sung: {additional_info.strip()}".strip()
            extracted["description"] = new_desc
            extracted["input_query"] = new_desc

            updated = resume_workflow(
                ticket_id,
                state_updates={
                    "extracted_data": extracted,
                    "missing_fields": [],
                    "description": new_desc,
                },
            )

            new_missing = updated.get("missing_fields") or [] if isinstance(updated, dict) else []
            new_status = updated.get("status") if isinstance(updated, dict) else None

            _persist_ticket_state(ticket_id, status=new_status, description=new_desc)

            submitted = False
            
            if not new_missing and new_status in {"Planned", "PendingApproval", None}:
                db = SessionLocal()
                try:
                    _submit_for_approval(db, ticket_id)
                    submitted = True
                except Exception:
                    submitted = False
                finally:
                    db.close()

            message = (
                "Đã cập nhật thông tin và gửi ticket sang approver để duyệt."
                if submitted
                else "Đã cập nhật thông tin bổ sung cho ticket."
            )

            return json.dumps(
                {
                    "ticket_id": ticket_id,
                    "updated": True,
                    "workflow_status": new_status,
                    "missing_fields": new_missing,
                    "submitted_for_approval": submitted,
                    "message": message,
                },
                ensure_ascii=False,
                default=str,
            )

        except Exception as exc:
            return json.dumps(
                {
                    "error": f"Không thể cập nhật ticket: {str(exc)}",
                    "ticket_id": ticket_id,
                },
                ensure_ascii=False,
            )

    @tool("tool_draft_action")
    def tool_draft_action(ticket_id: str) -> str:
        """Tạo kế hoạch hành động dự thảo cho một ticket đã tồn tại."""
        try:
            result = draft_action(
                state,
                ticket_id=ticket_id,
                user_role=user_role,
                user_id=user_id,
            )
            return json.dumps(result, ensure_ascii=False, default=str)
        except Exception as exc:
            return json.dumps({"error": str(exc)}, ensure_ascii=False)

    @tool("tool_get_ticket_status")
    def tool_get_ticket_status(ticket_id: str) -> str:
        """Kiểm tra trạng thái và thông tin hiện tại của một ticket."""
        db = SessionLocal()
        try:
            ticket = (
                db.query(Ticket)
                .filter(Ticket.id == ticket_id, Ticket.is_deleted.is_(False))
                .first()
            )
            if not ticket:
                return json.dumps({"error": f"Không tìm thấy ticket {ticket_id}"}, ensure_ascii=False)

            snapshot = get_workflow_snapshot(ticket_id)
            return json.dumps(
                {
                    "id": ticket.id,
                    "title": ticket.title,
                    "status": ticket.status,
                    "type": ticket.type,
                    "priority": ticket.priority,
                    "workflow_status": snapshot.get("status") if snapshot else ticket.status,
                    "missing_fields": snapshot.get("missing_fields") if snapshot else [],
                },
                ensure_ascii=False,
                default=str,
            )
        finally:
            db.close()

    @tool("tool_get_my_assignments")
    def tool_get_my_assignments() -> str:
        """Liệt kê các ticket đang được phân công cho người dùng hiện tại."""
        db = SessionLocal()
        try:
            tickets = (
                db.query(Ticket)
                .filter(Ticket.assigned_to == user_id, Ticket.is_deleted.is_(False))
                .order_by(Ticket.updated_at.desc())
                .all()
            )
            return json.dumps(
                {
                    "user_id": user_id,
                    "count": len(tickets),
                    "assignments": [
                        {
                            "ticket_id": ticket.id,
                            "title": ticket.title,
                            "status": ticket.status,
                            "type": ticket.type,
                            "priority": ticket.priority,
                        }
                        for ticket in tickets
                    ],
                },
                ensure_ascii=False,
                default=str,
            )
        except Exception as exc:
            return json.dumps({"error": str(exc), "assignments": []}, ensure_ascii=False)
        finally:
            db.close()

    @tool("tool_confirm_execution")
    def tool_confirm_execution(ticket_id: str) -> str:
        """Xác nhận và resume workflow ticket cho approver hoặc admin."""
        if user_role not in {"approver", "admin"}:
            return json.dumps(
                {
                    "error": "Chỉ approver hoặc admin mới có thể xác nhận thực thi ticket.",
                    "requires_approval": True,
                },
                ensure_ascii=False,
            )
        db = SessionLocal()
        try:
            ticket = db.query(Ticket).filter(Ticket.id == ticket_id, Ticket.is_deleted.is_(False)).first()
            
            if not ticket or ticket.status != "PendingApproval":
                return json.dumps({"error": f"Không tìm thấy ticket {ticket_id} hoặc ticket không ở trạng thái PendingApproval."}, ensure_ascii=False)
        
        # Optional: check approval decision
            from app.models.approval import Approval
            approval = db.query(Approval).filter(Approval.ticket_id == ticket_id).first()
            if approval and approval.decision != "approved":
                return json.dumps({"error": "Approval chưa được duyệt."}, ensure_ascii=False)

            result = resume_workflow(ticket_id, approval_status="approved", approver_id=user_id)
            new_status = result.get("status") if isinstance(result, dict) else None
            _persist_ticket_state(ticket_id, status=new_status)

            return json.dumps({
                "ticket_id": ticket_id,
                "workflow_status": new_status,
                "execution_result": result.get("execution_result") if isinstance(result, dict) else None,
                "message": "Đã xác nhận và thực thi thành công.",
            }, ensure_ascii=False, default=str)
        except Exception as exc:
            return json.dumps({"error": str(exc)}, ensure_ascii=False)
        finally:
            db.close()


    @tool("tool_approve_ticket")
    def tool_approve_ticket(ticket_id: str, notes: str = "") -> str:
        """Duyệt và thực thi một ticket đang chờ duyệt.

        Args:
            ticket_id: ID của ticket cần duyệt.
            notes: Ghi chú duyệt tùy chọn.
        """
        role = str(user_role).strip().lower()
        if role not in {"approver", "admin"}:
            return json.dumps(
                {"error": "Chỉ approver hoặc admin mới được duyệt ticket."},
                ensure_ascii=False,
            )

        db = SessionLocal()
        try:
            ticket = (
                db.query(Ticket)
                .filter(Ticket.id == ticket_id, Ticket.is_deleted.is_(False))
                .first()
            )
            if not ticket or ticket.status != "PendingApproval":
                return json.dumps(
                    {"error": "Ticket không tồn tại hoặc không ở trạng thái PendingApproval."},
                    ensure_ascii=False,
                )

            from app.models.approval import Approval
            approval = db.query(Approval).filter(Approval.ticket_id == ticket_id).first()
            if not approval:
                return json.dumps({"error": "Không tìm thấy bản ghi approval."}, ensure_ascii=False)

            from app.core.security import build_approval_payload
            from app.services.approval_service import (
                ApprovalAlreadyDecidedError,
                ApprovalPayloadChangedError,
                ApprovalPermissionError,
                ApprovalService,
            )

            try:
                ApprovalService(db).decide_approval(
                    approval.id,
                    "approve",
                    approver_id=user_id,
                    approver_role=role,
                    payload=build_approval_payload(ticket),
                    notes=notes.strip() or None,
                    created_by_id=ticket.created_by,
                )
            except (
                ApprovalAlreadyDecidedError,
                ApprovalPayloadChangedError,
                ApprovalPermissionError,
                ValueError,
            ) as exc:
                return json.dumps({"error": str(exc)}, ensure_ascii=False)

            result = resume_workflow(
                ticket_id,
                approval_status="approved",
                approver_id=user_id,
                approval_notes=notes.strip(),
            )
            final_status = result.get("status") if isinstance(result, dict) else None
            if final_status:
                _persist_ticket_state(ticket_id, status=final_status)

            return json.dumps(
                {
                    "ticket_id": ticket_id,
                    "decision": "approved",
                    "workflow_status": final_status,
                    "execution_result": result.get("execution_result") if isinstance(result, dict) else None,
                    "message": "Đã duyệt ticket và thực thi thành công.",
                },
                ensure_ascii=False,
                default=str,
            )
        except Exception as exc:
            return json.dumps({"error": str(exc)}, ensure_ascii=False)
        finally:
            db.close()

    @tool("tool_get_workflow_knowledge")
    def tool_get_workflow_knowledge(ticket_type: str = "") -> str:
        """Lấy kiến thức quy trình xử lý theo loại ticket.

        Args:
            ticket_type: software_support | device_request | access_request.
                Để trống để lấy tất cả.
        """
        db = SessionLocal()
        try:
            from app.models.workflow_knowledge import WorkflowKnowledge

            query = db.query(WorkflowKnowledge)
            ticket_type = (ticket_type or "").strip().lower()
            if ticket_type and ticket_type not in {"", "all", "tất cả"}:
                query = query.filter(WorkflowKnowledge.ticket_type == ticket_type)

            rows = query.order_by(
                WorkflowKnowledge.ticket_type,
                WorkflowKnowledge.step_order,
            ).all()
            return json.dumps(
                {
                    "source": "database",
                    "count": len(rows),
                    "knowledge": [
                        {
                            "id": row.id,
                            "ticket_type": row.ticket_type,
                            "step_order": row.step_order,
                            "step_name": row.step_name,
                            "description": row.description,
                            "related_policies": row.related_policies,
                            "conditions": row.conditions,
                            "owner_role": row.owner_role,
                        }
                        for row in rows
                    ],
                },
                ensure_ascii=False,
                default=str,
            )
        except Exception as exc:
            return json.dumps({"error": str(exc), "knowledge": []}, ensure_ascii=False)
        finally:
            db.close()


    @tool("tool_list_pending_approvals")
    def tool_list_pending_approvals() -> str:
        """Liệt kê các ticket đang ở trạng thái PendingApproval (dành cho approver/admin)."""
        if user_role not in {"approver", "admin"}:
            return json.dumps(
                {"error": "Chỉ approver hoặc admin mới được xem danh sách chờ duyệt.", "tickets": []},
                ensure_ascii=False,
            )
        
        result = list_pending_approvals(
        state,
        approver_role=user_role,
        )
        return json.dumps(result, ensure_ascii=False, default=str)
    

    return [
        tool_read_policy,
        tool_create_ticket,
        tool_update_ticket_info,
        tool_draft_action,
        tool_get_ticket_status,
        tool_get_my_assignments,
        tool_confirm_execution,
        tool_approve_ticket,
        tool_get_workflow_knowledge,
        tool_list_pending_approvals
    ]
