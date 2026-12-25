from __future__ import annotations

import os
from functools import lru_cache
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    DATABASE_URL: str = "sqlite:///./ai_assistant.db"
    CHECKPOINTER_DB_URL: str = "sqlite:///./checkpoints.db"

    SECRET_KEY: str = "change-this-secret-key-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    OPENAI_API_KEY: str | None = None
    OPENAI_MODEL: str = "gpt-6-luna"

    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # Không khai báo CORS_ORIGINS trong Settings

    @property
    def cors_origins_list(self) -> List[str]:
        """Đọc trực tiếp từ biến môi trường để tránh lỗi parse của Pydantic."""
        raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
        return [origin.strip() for origin in raw.split(",") if origin.strip()]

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