"""v0.2 Embedding tracking table

Revision ID: 006
Revises: 005
Create Date: 2026-07-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID


revision: str = "006"
down_revision: Union[str, None] = "005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "event_embeddings",
        sa.Column("event_id", UUID(), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("embedding_model", sa.String(100), nullable=False),
        sa.Column("tenant_id", UUID(), nullable=False),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
        sa.PrimaryKeyConstraint("event_id", "embedding_model"),
    )
    op.create_index("idx_embeddings_tenant", "event_embeddings", ["tenant_id", sa.text("indexed_at DESC")])


def downgrade() -> None:
    op.drop_table("event_embeddings")
