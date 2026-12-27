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

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origins_list(self) -> List[str]:
        
        raw = self.CORS_ORIGINS.strip()
        if not raw:
            return []
        # Hỗ trợ cả JSON array và comma-separated
        if raw.startswith("[") and raw.endswith("]"):
            import json
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return [str(x).strip() for x in parsed if str(x).strip()]
            except json.JSONDecodeError:
                pass
        return [o.strip() for o in raw.split(",") if o.strip()]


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