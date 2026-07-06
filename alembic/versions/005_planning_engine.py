"""v0.2 Planning Engine data model — plans + plan_tasks

Revision ID: 005
Revises: 004
Create Date: 2026-07-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY


revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "plans",
        sa.Column("id", UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", UUID(), nullable=False),
        sa.Column("anchor_entity_id", UUID(), sa.ForeignKey("entities.id"), nullable=False),
        sa.Column("context_id", UUID(), sa.ForeignKey("contexts.id"), nullable=True),
        sa.Column("context_version", sa.Integer(), nullable=True),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("sub_goals", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("status", sa.String(20), nullable=False, server_default="generating"),
        sa.Column("overall_confidence", sa.Numeric(4, 3), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("based_on_event_ids", ARRAY(UUID()), server_default="{}"),
    )
    op.create_index("idx_plans_tenant_entity", "plans", ["tenant_id", "anchor_entity_id", "status"])
    op.create_index("idx_plans_context", "plans", ["context_id"])
    op.execute("""
        CREATE UNIQUE INDEX idx_plans_entity_active
        ON plans(tenant_id, anchor_entity_id)
        WHERE status IN ('generating', 'draft', 'active')
    """)
    op.execute("""
        ALTER TABLE plans ADD CONSTRAINT ck_plans_status CHECK (
            status IN ('generating', 'draft', 'active', 'completed', 'abandoned')
        )
    """)

    op.create_table(
        "plan_tasks",
        sa.Column("id", UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("plan_id", UUID(), sa.ForeignKey("plans.id"), nullable=False),
        sa.Column("tenant_id", UUID(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("priority_score", sa.Numeric(4, 3), nullable=False, server_default="0.5"),
        sa.Column("confidence_score", sa.Numeric(4, 3), nullable=False, server_default="0.5"),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column("dependencies", ARRAY(UUID()), server_default="{}"),
        sa.Column("assigned_processor", sa.String(50), nullable=True),
        sa.Column("estimated_effort", sa.String(50), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("execution_event_id", UUID(), sa.ForeignKey("events.id"), nullable=True),
    )
    op.create_index("idx_plan_tasks_plan", "plan_tasks", ["plan_id", "step_order"])
    op.create_index("idx_plan_tasks_tenant", "plan_tasks", ["tenant_id", "status"])
    op.execute("""
        CREATE INDEX idx_plan_tasks_processor
        ON plan_tasks(assigned_processor, status)
        WHERE assigned_processor IS NOT NULL
    """)
    op.execute("""
        ALTER TABLE plan_tasks ADD CONSTRAINT ck_plan_tasks_status CHECK (
            status IN ('pending', 'in_progress', 'done', 'skipped', 'failed')
        )
    """)


def downgrade() -> None:
    op.drop_table("plan_tasks")
    op.drop_table("plans")
