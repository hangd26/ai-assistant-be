from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.user import User


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Giải mã JWT và tải người dùng được xác thực từ cơ sở dữ liệu."""

    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        claims = decode_access_token(token)
        subject = claims.get("sub")
        if not subject:
            raise credentials_error
    except (JWTError, HTTPException):
        raise credentials_error

    user = db.query(User).filter(User.id == str(subject)).first()
    if user is None:
        raise credentials_error

    token_role = claims.get("role")
    if token_role is not None and token_role != user.role:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Token role không phù hợp với vai trò user hiện tại",
        )

    return user


def get_current_active_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Trả về một người dùng được xác thực và hoạt động; người dùng không có vai trò hoặc bị vô hiệu hóa sẽ bị từ chối."""

    if not getattr(current_user, "role", None):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Vai trò User không được tích hợp vào hệ thống.",
        )
    # TODO: add an is_active field to User once account disablement is part of the schema.
    return current_user


def require_role(allowed_roles: Sequence[str]) -> Callable[..., User]:
    """Tạo một dependency đảm bảo người dùng hiện tại có vai trò RBAC được cho phép."""

    allowed = {str(role).strip() for role in allowed_roles}

    def role_dependency(
        current_user: Annotated[User, Depends(get_current_active_user)],
    ) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role}' is not allowed; expected: {sorted(allowed)}",
            )
        return current_user

    return role_dependency