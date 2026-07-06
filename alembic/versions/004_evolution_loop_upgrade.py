"""v0.2 Evolution Loop upgrade — metric columns + drift log

Revision ID: 004
Revises: 003
Create Date: 2026-07-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID


revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # decision_outcomes: context_id → nullable (Task 完成时可能无 Context)
    op.execute("ALTER TABLE decision_outcomes ALTER COLUMN context_id DROP NOT NULL")

    # metric 列
    op.execute("ALTER TABLE decision_outcomes ADD COLUMN IF NOT EXISTS metric_type VARCHAR(50)")
    op.execute("ALTER TABLE decision_outcomes ADD COLUMN IF NOT EXISTS metric_value NUMERIC(12,4)")

    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_outcomes_metric_type
        ON decision_outcomes(tenant_id, metric_type, signaled_at DESC)
    """)

    # 漂移检测日志表
    op.create_table(
        "assessor_drift_log",
        sa.Column("id", UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", UUID(), nullable=False),
        sa.Column("assessor_version", sa.String(50), nullable=False),
        sa.Column("decision_type", sa.String(100), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("total_signals", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("human_override_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("drift_rate", sa.Numeric(5, 4), nullable=False, server_default="0"),
        sa.Column("alert_threshold", sa.Numeric(5, 4), nullable=False, server_default="0.30"),
        sa.Column("is_alert", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
    )
    op.create_index(
        "idx_drift_log_tenant_assessor",
        "assessor_drift_log",
        ["tenant_id", "assessor_version", sa.text("period_start DESC")],
    )
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_drift_log_alerts
        ON assessor_drift_log(tenant_id, is_alert) WHERE is_alert = TRUE
    """)


def downgrade() -> None:
    op.drop_table("assessor_drift_log")
    op.execute("ALTER TABLE decision_outcomes DROP COLUMN IF EXISTS metric_value")
    op.execute("ALTER TABLE decision_outcomes DROP COLUMN IF EXISTS metric_type")
    op.execute("ALTER TABLE decision_outcomes ALTER COLUMN context_id SET NOT NULL")
