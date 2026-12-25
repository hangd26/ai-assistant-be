"""allow tickets to remain unclassified until triage

Revision ID: c4d2e8a91f30
Revises: e22a6f2b031c
Create Date: 2026-12-21
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4d2e8a91f30"
down_revision: Union[str, Sequence[str], None] = "e22a6f2b031c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("tickets") as batch_op:
        batch_op.alter_column(
            "type",
            existing_type=sa.String(length=30),
            nullable=True,
        )


def downgrade() -> None:
    op.execute("UPDATE tickets SET type = 'software_support' WHERE type IS NULL")
    with op.batch_alter_table("tickets") as batch_op:
        batch_op.alter_column(
            "type",
            existing_type=sa.String(length=30),
            nullable=False,
        )
