"""rename ticket creation timestamp column

Revision ID: e22a6f2b031c
Revises: d1f6c2a9037e
Create Date: 2026-12-20
"""
from typing import Sequence, Union

from alembic import op


revision: str = "e22a6f2b031c"
down_revision: Union[str, Sequence[str], None] = "d1f6c2a9037e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "tickets",
        "created_at",
        new_column_name="ticket_created_datetime",
    )


def downgrade() -> None:
    op.alter_column(
        "tickets",
        "ticket_created_datetime",
        new_column_name="created_at",
    )
