"""add soft-delete fields to tickets

Revision ID: d1f6c2a9037e
Revises: b8d6fbf2158d
Create Date: 2026-12-20
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "d1f6c2a9037e"
down_revision: Union[str, Sequence[str], None] = "b8d6fbf2158d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tickets",
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("tickets", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("tickets", "deleted_at")
    op.drop_column("tickets", "is_deleted")
