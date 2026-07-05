"""v0.1.1 supplemental tables

Revision ID: 002
Revises: 001
Create Date: 2026-07-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "workflow_runs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", UUID(as_uuid=True), nullable=False),
        sa.Column("workflow_type", sa.String(100), nullable=False),
        sa.Column("processor_id", sa.String(50), nullable=False),
        sa.Column("external_ref_id", sa.String(255), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default=sa.text("'running'")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome", JSONB, server_default=sa.text("'{}'::jsonb")),
        sa.Column("based_on_event_ids", ARRAY(UUID), server_default=sa.text("'{}'")),
    )
    op.execute(
        "ALTER TABLE workflow_runs ADD CONSTRAINT ck_workflow_runs_status "
        "CHECK (status IN ('running','completed','failed','abandoned'))"
    )
    op.create_index("idx_workflow_runs_tenant", "workflow_runs", ["tenant_id", "workflow_type", "status"])
    op.create_index("idx_workflow_runs_extref", "workflow_runs", ["processor_id", "external_ref_id"])

    op.create_table(
        "workflow_steps",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("workflow_run_id", UUID(as_uuid=True), sa.ForeignKey("workflow_runs.id"), nullable=False),
        sa.Column("step_name", sa.String(100), nullable=False),
        sa.Column("step_order", sa.Integer, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("event_id", UUID(as_uuid=True), nullable=True),
    )
    op.execute(
        "ALTER TABLE workflow_steps ADD CONSTRAINT ck_workflow_steps_status "
        "CHECK (status IN ('pending','running','completed','failed','skipped'))"
    )
    op.create_index("idx_workflow_steps_run", "workflow_steps", ["workflow_run_id", "step_order"])

    op.create_table(
        "decision_outcomes",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", UUID(as_uuid=True), nullable=False),
        sa.Column("context_id", UUID(as_uuid=True), sa.ForeignKey("contexts.id"), nullable=False),
        sa.Column("context_version", sa.Integer, nullable=False),
        sa.Column("assessor_version", sa.String(50), nullable=True),
        sa.Column("decision_type", sa.String(100), nullable=False),
        sa.Column("outcome_signal", sa.String(20), nullable=False),
        sa.Column("outcome_detail", JSONB, server_default=sa.text("'{}'::jsonb")),
        sa.Column("signaled_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
        sa.Column("signal_source", sa.String(20), nullable=False),
    )
    op.execute(
        "ALTER TABLE decision_outcomes ADD CONSTRAINT ck_outcomes_signal "
        "CHECK (outcome_signal IN ('positive','negative','neutral','pending'))"
    )
    op.execute(
        "ALTER TABLE decision_outcomes ADD CONSTRAINT ck_outcomes_source "
        "CHECK (signal_source IN ('human','system','rule'))"
    )
    op.create_index("idx_outcomes_context", "decision_outcomes", ["context_id"])
    op.create_index("idx_outcomes_tenant_type", "decision_outcomes", ["tenant_id", "decision_type", "signaled_at"])
    op.create_index("idx_outcomes_assessor_ver", "decision_outcomes", ["assessor_version", "outcome_signal"])


def downgrade() -> None:
    op.drop_table("workflow_steps")
    op.drop_table("decision_outcomes")
    op.drop_table("workflow_runs")
