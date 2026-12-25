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
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # Đổi thành str để tránh lỗi parse JSON trên Render
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origins_list(self) -> List[str]:
        """Trả về list đã được parse từ chuỗi CORS_ORIGINS."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @field_validator("SECRET_KEY")
    @classmethod
    def secret_key_not_default_in_prod(cls, v: str, info) -> str:
        env = (info.data.get("ENVIRONMENT") or "development").lower()
        if env == "production" and v == "change-this-secret-key-in-production":
            raise ValueError("SECRET_KEY must be changed in production environment.")
        return v


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()