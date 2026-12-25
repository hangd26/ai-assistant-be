from __future__ import annotations

import uuid
from typing import Annotated, Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.chat import ChatMessage
from app.models.user import User
from app.graph.chat_agent import run_chat_agent

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatMessageIn(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    reply: str
    session_id: str
    policies: Optional[List[Dict[str, Any]]] = None
    draft_pending: Optional[Dict[str, Any]] = None
    requires_confirmation: bool = False



class ConfirmRequest(BaseModel):
    ticket_id: str
    session_id: Optional[str] = None

@router.post("/confirm", response_model=ChatResponse)
async def confirm_execution(
    payload: ConfirmRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    if current_user.role not in {"approver", "admin"}:
        raise HTTPException(status_code=403, detail="Chỉ approver/admin được xác nhận")

    # Gọi tool hoặc resume trực tiếp
    from app.graph.graph import resume_workflow
    result = resume_workflow(payload.ticket_id, approval_status="approved", approver_id=current_user.id)
    
    reply = f"Đã xác nhận và thực thi ticket {payload.ticket_id}. Trạng thái mới: {result.get('status', 'Unknown')}"
    
    # Lưu vào history nếu có session
    # ... (tương tự logic lưu message)

    return ChatResponse(reply=reply, session_id=payload.session_id or str(uuid.uuid4()), requires_confirmation=False)


@router.post("", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ChatResponse:
    session_id = payload.session_id or str(uuid.uuid4())

    # Lấy lịch sử gần nhất trước khi thêm tin nhắn mới
    history_rows = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.session_id == session_id,
            ChatMessage.user_id == current_user.id,
        )
        .order_by(ChatMessage.created_at.asc())
        .limit(20)
        .all()
    )

    history = [
        {"role": row.role, "content": row.content}
        for row in history_rows[-8:]
    ]

    # Lưu tin nhắn của user
    user_msg = ChatMessage(
        id=str(uuid.uuid4()),
        session_id=session_id,
        user_id=current_user.id,
        role="user",
        content=payload.message,
    )
    db.add(user_msg)

    try:
        agent_result = run_chat_agent(
            payload.message,
            history=history,
            current_user_id=current_user.id,
            current_user_role=current_user.role,
        )
        reply = agent_result.get("reply") or "Xin lỗi, tôi chưa thể tạo phản hồi lúc này."
        policies = agent_result.get("policies")
        draft_pending = agent_result.get("draft_pending")
        requires_confirmation = bool(agent_result.get("requires_confirmation"))
    except Exception as exc:
        reply = f"Xin lỗi, có lỗi xảy ra khi xử lý yêu cầu: {exc}"
        policies = None
        draft_pending = None
        requires_confirmation = False

    # Lưu phản hồi của assistant
    assistant_msg = ChatMessage(
        id=str(uuid.uuid4()),
        session_id=session_id,
        user_id=current_user.id,
        role="assistant",
        content=reply,
    )
    db.add(assistant_msg)
    db.commit()

    return ChatResponse(
        reply=reply,
        session_id=session_id,
        policies=policies,
        draft_pending=draft_pending,
        requires_confirmation=requires_confirmation,
    )


@router.get("/history/{session_id}")
async def get_chat_history(
    session_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Lấy lịch sử chat của một session (chỉ của user hiện tại)."""
    rows = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.session_id == session_id,
            ChatMessage.user_id == current_user.id,
        )
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    return [
        {
            "role": r.role,
            "content": r.content,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.get("/sessions")
async def list_sessions(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Danh sách các session của user hiện tại."""
    from sqlalchemy import func

    rows = (
        db.query(
            ChatMessage.session_id,
            func.max(ChatMessage.created_at).label("updated_at"),
            func.min(ChatMessage.content).label("first_content"),
        )
        .filter(ChatMessage.user_id == current_user.id)
        .group_by(ChatMessage.session_id)
        .order_by(func.max(ChatMessage.created_at).desc())
        .limit(50)
        .all()
    )

    return [
        {
            "session_id": r.session_id,
            "title": (r.first_content or "Cuộc trò chuyện")[:40],
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }
        for r in rows
    ]


@router.delete("/session/{session_id}")
async def clear_session(
    session_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    deleted = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.session_id == session_id,
            ChatMessage.user_id == current_user.id,
        )
        .delete()
    )
    db.commit()
    return {"ok": True, "deleted": deleted}
