from __future__ import annotations
import datetime

from fastapi import FastAPI

from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings

from app.api.chat import router as chat_router

from app.api.approvals import router as approvals_router
from app.api.auth import router as auth_router
from app.api.evaluation import router as evaluation_router
from app.api.ticket import router as tickets_router
from app.api.tools import router as tools_router
from app.api.workflows import router as workflows_router


app = FastAPI(
    title="AI Internal Assistant",
    version="1.0.0",
    description="Vé phân quyền RBAC quy trình duyệt qua cổng LangGraph và openAI.",
)


settings = get_settings()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,   # dùng property mới
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)



app.include_router(tickets_router)
app.include_router(approvals_router)
app.include_router(tools_router)
app.include_router(evaluation_router)
app.include_router(auth_router)
app.include_router(workflows_router)
app.include_router(chat_router)


@app.get("/health")
def health() -> dict[str, str]:
    """Health check endpoint. Trả về trạng thái hoạt động của backend."""

    return {
        "status": "ok",
        "service": "ai-assistant-backend"
        }


def migration_command_hint() -> str:
    """Quay lại lệnh triển khai cho việc áp dụng tất cả các bản cập nhật đang chờ."""

    return "alembic upgrade head"
