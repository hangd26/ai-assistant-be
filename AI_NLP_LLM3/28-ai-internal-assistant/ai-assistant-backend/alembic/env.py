from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.models.base import Base
from app.models.approval import Approval
from app.models.asset import Asset
from app.models.chat import ChatMessage
from app.models.log import IdempotencyKey
from app.models.policy import Policy
from app.models.ticket import Ticket
from app.models.user import User
from app.models.workflow_knowledge import WorkflowKnowledge

# Import all models here so SQLAlchemy registers every table in Base.metadata.
from app.models import (  # noqa: F401
    Approval,
    Asset,
    Base,
    ChatMessage,
    IdempotencyKey,
    Policy,
    Ticket,
    User,
    WorkflowKnowledge,
)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


target_metadata = Base.metadata


database_url = get_settings().DATABASE_URL
config.set_main_option("sqlalchemy.url", database_url)


def run_migrations_offline() -> None:
    """Tạo SQL để dịch chuyển dữ liệu mà không cần kết nối dữ liệu online."""

    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Tạo một engine và áp dụng các migration với kết nối cơ sở dữ liệu trực tiếp."""

    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
