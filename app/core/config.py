from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Áp dụng cấu hình ứng dụng được tải từ các biến môi trường hoặc .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Database
    DATABASE_URL: str = "sqlite:///./ai_assistant.db"
    CHECKPOINTER_DB_URL: str = "sqlite:///./checkpoints.db"

    # Auth / JWT
    SECRET_KEY: str = "change-this-secret-key-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # OpenAI / LLM
    OPENAI_API_KEY: str | None = None
    OPENAI_MODEL: str = "gpt-6-luna"

    # App
    ENVIRONMENT: str = "development"  # development | staging | production
    DEBUG: bool = False
    CORS_ORIGINS: List[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    @field_validator("SECRET_KEY")
    @classmethod
    def secret_key_not_default_in_prod(cls, v: str, info) -> str:
        env = (info.data.get("ENVIRONMENT") or "development").lower()
        if env == "production" and v == "change-this-secret-key-in-production":
            raise ValueError("SECRET_KEY must be changed in production environment.")
        return v

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors(cls, v):
        if isinstance(v, str):
            # Hỗ trợ dạng "http://a.com,http://b.com" trong .env
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Trả về cấu hình đã được lưu cache để các giá trị từ môi trường và .env chỉ được đọc một lần."""
    return Settings()