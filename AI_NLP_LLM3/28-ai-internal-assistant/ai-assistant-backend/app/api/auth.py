from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_role
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class DemoLoginRequest(BaseModel):
    role: Literal["sender", "support", "approver", "admin"]


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    role: str


class CreateUserRequest(BaseModel):
    username: str
    email: str
    password: str
    role: Literal["sender", "support", "approver", "admin"]


class CreateUserResponse(BaseModel):
    id: str
    user_id: str
    username: str
    email: str
    role: str


class UserMeResponse(BaseModel):
    id: str
    username: str
    role: str


DEMO_USERS = {
    "sender": ("sender-1", "sender", "sender@example.com"),
    "support": ("support-1", "support", "support@example.com"),
    "approver": ("approver-1", "approver", "approver@example.com"),
    "admin": ("admin-1", "admin", "admin@example.com"),
}


def _get_or_create_demo_user(db: Session, role: str) -> User:
    """Tái sử dụng một tài khoản demo hiện có hoặc tạo một tài khoản mới mà không gây ra lỗi trùng lặp tên người dùng."""

    user_id, username, email = DEMO_USERS[role]
    
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        user = db.query(User).filter(User.id == user_id).first()

    if user is None:
        user = User(
            id=user_id,
            username=username,
            email=email,
            role=role,
            hashed_password=hash_password("demo123"),
        )
        db.add(user)
        
    else:
        user.role = role
        user.hashed_password = hash_password("demo123")
        
    db.commit()
    db.refresh(user)
    return user



@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    """Xác thực người dùng và trả về token truy cập JWT."""
    user = db.query(User).filter(User.username == payload.username).first()

    # Hỗ trợ demo login nếu user chưa tồn tại và password đúng
    if user is None and payload.password == "demo123":
        demo_role = next(
            (role for role, details in DEMO_USERS.items() if details[1] == payload.username),
            None,
        )
        if demo_role:
            user = _get_or_create_demo_user(db, demo_role)

    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Tên đăng nhập hoặc mật khẩu không đúng",
        )

    token = create_access_token(user.id, role=user.role)
    return TokenResponse(access_token=token, user_id=user.id, role=user.role)


@router.post("/demo-login", response_model=TokenResponse)
def demo_login(
    payload: DemoLoginRequest,
    db: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    """Endpoint demo để nhanh chóng chuyển vai trò (chỉ dùng trong giai doạn development)."""
    user = _get_or_create_demo_user(db, payload.role)
    token = create_access_token(user.id, role=user.role)
    return TokenResponse(access_token=token, user_id=user.id, role=user.role)


@router.get("/me", response_model=UserMeResponse)
def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserMeResponse:
    """Trả về thông tin người dùng đã xác thực."""
    return UserMeResponse(
        id=current_user.id,
        username=current_user.username,
        role=current_user.role,
    )


@router.post("/users", response_model=CreateUserResponse)
def create_user(
    payload: CreateUserRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role(["admin"]))],
) -> CreateUserResponse:
    """Admin tạo tài khoản mới (password được hash bằng bcrypt)."""
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Username đã tồn tại")
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email đã tồn tại")

    user = User(
        id=str(uuid.uuid4()),
        username=payload.username.strip(),
        email=payload.email.strip(),
        role=payload.role,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return CreateUserResponse(
        id=user.id,
        user_id=user.id,
        username=user.username,
        email=user.email,
        role=user.role,
    )


@router.get("/users", response_model=list[CreateUserResponse])
def list_users(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role(["admin"]))],
) -> list[CreateUserResponse]:
    """Liệt kê tất cả tài khoản (chỉ tài khoản Admin)."""
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [
        CreateUserResponse(
            id=user.id,
            user_id=user.id,
            username=user.username,
            email=user.email,
            role=user.role,
        )
        for user in users
    ]


@router.delete("/users/{user_id}")
def delete_user(
    user_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_role(["admin"]))],
) -> dict[str, bool]:
    """Admin xóa tài khoản không còn được tham chiếu bởi dữ liệu khác."""
    if user_id == current_user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Không thể xóa tài khoản đang đăng nhập.")

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tài khoản.")

    if user.role == "admin":
        admin_count = db.query(User).filter(User.role == "admin").count()
        if admin_count <= 1:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Không thể xóa quản trị viên cuối cùng.")

    db.delete(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Không thể xóa tài khoản vì vẫn còn ticket, lịch sử chat hoặc dữ liệu liên quan.",
        ) from exc

    return {"ok": True}
