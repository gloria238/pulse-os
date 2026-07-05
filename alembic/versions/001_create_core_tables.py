"""v0.1 core tables

Revision ID: 001
Revises:
Create Date: 2026-07-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    op.create_table(
        "raw_events",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", UUID(as_uuid=True), nullable=False),
        sa.Column("source_type", sa.String(50), nullable=False),
        sa.Column("source_id", sa.String(255), nullable=True),
        sa.Column("raw_payload", JSONB, nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
    )
    op.create_index("idx_raw_events_tenant", "raw_events", ["tenant_id", "received_at"])
    op.execute(
        "CREATE UNIQUE INDEX idx_raw_events_dedup ON raw_events(tenant_id, source_type, source_id) "
        "WHERE source_id IS NOT NULL"
    )

    op.create_table(
        "events",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", UUID(as_uuid=True), nullable=False),
        sa.Column("schema_version", sa.Integer, nullable=False, server_default=sa.text("1")),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
        sa.Column("source_type", sa.String(50), nullable=False),
        sa.Column("source_id", sa.String(255), nullable=True),
        sa.Column("raw_event_id", UUID(as_uuid=True), sa.ForeignKey("raw_events.id")),
        sa.Column("type", sa.String(100), nullable=False),
        sa.Column("domain", sa.String(50), nullable=False),
        sa.Column("entities", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("metadata", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.create_index("idx_events_tenant_occurred", "events", ["tenant_id", "occurred_at"])
    op.create_index("idx_events_tenant_type", "events", ["tenant_id", "type"])
    op.create_index("idx_events_entities", "events", ["entities"], postgresql_using="GIN")

    op.create_table(
        "entities",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", UUID(as_uuid=True), nullable=False),
        sa.Column("type", sa.String(50), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("aliases", ARRAY(sa.String), server_default=sa.text("'{}'")),
        sa.Column("attributes", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
    )
    op.create_index("idx_entities_tenant_type", "entities", ["tenant_id", "type"])
    op.create_index("idx_entities_aliases", "entities", ["aliases"], postgresql_using="GIN")

    op.create_table(
        "assessments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", UUID(as_uuid=True), sa.ForeignKey("events.id"), nullable=False),
        sa.Column("assessor_type", sa.String(20), nullable=False),
        sa.Column("assessor_id", sa.String(255), nullable=False),
        sa.Column("assessor_version", sa.String(50), nullable=False),
        sa.Column("assessment_type", sa.String(50), nullable=False),
        sa.Column("score", sa.Numeric(4, 3), nullable=False),
        sa.Column("reason", sa.Text, nullable=True),
        sa.Column("assessed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
    )
    op.execute(
        "ALTER TABLE assessments ADD CONSTRAINT ck_assessments_assessor_type "
        "CHECK (assessor_type IN ('system','rule','ai','human'))"
    )
    op.execute(
        "ALTER TABLE assessments ADD CONSTRAINT ck_assessments_score_range "
        "CHECK (score >= 0 AND score <= 1)"
    )
    op.create_index("idx_assessments_tenant_event", "assessments", ["tenant_id", "event_id"])
    op.create_index("idx_assessments_type_assessor", "assessments", ["assessment_type", "assessor_type", "assessed_at"])

    op.create_table(
        "event_schemas",
        sa.Column("type", sa.String(100), primary_key=True),
        sa.Column("domain", sa.String(50), nullable=False),
        sa.Column("version", sa.String(20), nullable=False, server_default=sa.text("'1.0.0'")),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("payload_schema", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("entity_roles", ARRAY(sa.String), server_default=sa.text("'{}'")),
        sa.Column("deprecated", sa.Boolean, nullable=False, server_default=sa.text("FALSE")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
    )

    op.create_table(
        "entity_context_index",
        sa.Column("tenant_id", UUID(as_uuid=True), nullable=False),
        sa.Column("entity_id", UUID(as_uuid=True), sa.ForeignKey("entities.id"), nullable=False),
        sa.Column("context_id", UUID(as_uuid=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
        sa.PrimaryKeyConstraint("tenant_id", "entity_id", "context_id"),
    )

    op.create_table(
        "contexts",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", UUID(as_uuid=True), nullable=False),
        sa.Column("anchor_type", sa.String(20), nullable=False),
        sa.Column("anchor_id", UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default=sa.text("'fresh'")),
        sa.Column("summary", sa.Text, nullable=True),
        sa.Column("key_entities", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("timeline", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("based_on_event_ids", ARRAY(UUID), server_default=sa.text("'{}'")),
        sa.Column("based_on_assessment_ids", ARRAY(UUID), server_default=sa.text("'{}'")),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer, nullable=False, server_default=sa.text("1")),
    )
    op.execute(
        "ALTER TABLE contexts ADD CONSTRAINT ck_contexts_anchor_type "
        "CHECK (anchor_type IN ('entity','topic'))"
    )
    op.execute(
        "ALTER TABLE contexts ADD CONSTRAINT ck_contexts_status "
        "CHECK (status IN ('fresh','stale','rebuilding','archived'))"
    )
    op.create_index("idx_contexts_tenant_anchor", "contexts", ["tenant_id", "anchor_type", "anchor_id"])
    op.create_index("idx_contexts_status", "contexts", ["status"])
    op.execute(
        "CREATE UNIQUE INDEX idx_contexts_anchor_active ON contexts(tenant_id, anchor_type, anchor_id) "
        "WHERE status != 'archived'"
    )


def downgrade() -> None:
    op.drop_table("entity_context_index")
    op.drop_table("contexts")
    op.drop_table("assessments")
    op.drop_table("event_schemas")
    op.drop_table("events")
    op.drop_table("entities")
    op.drop_table("raw_events")
