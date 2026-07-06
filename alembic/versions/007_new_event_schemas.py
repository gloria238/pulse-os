"""v0.2 Seed new event schemas — Planning + Evolution Loop events

Revision ID: 007
Revises: 006
Create Date: 2026-07-06
"""
from typing import Sequence, Union

from alembic import op


revision: str = "007"
down_revision: Union[str, None] = "006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


SCHEMAS = [
    # Planning Engine events
    ("plan.created", "workflow", "Plan 生成完成",
     '{"goal":{"type":"string"},"plan_id":{"type":"string"},"overall_confidence":{"type":"number"}}',
     ["company", "person", "project"]),
    ("plan.task.started", "workflow", "Task 开始执行",
     '{"task_id":{"type":"string"},"plan_id":{"type":"string"},"assigned_to":{"type":"string"}}',
     []),
    ("plan.task.completed", "workflow", "Task 执行完成",
     '{"task_id":{"type":"string"},"plan_id":{"type":"string"},"result":{"type":"string"},"success":{"type":"boolean"}}',
     []),
    ("plan.completed", "workflow", "Plan 全部完成",
     '{"plan_id":{"type":"string"},"completion_rate":{"type":"number"},"completed_tasks":{"type":"integer"}}',
     []),
    # System observability events
    ("system.drift.alert", "internal", "Assessor 漂移告警",
     '{"assessor_version":{"type":"string"},"drift_rate":{"type":"number"},"decision_type":{"type":"string"}}',
     []),
]


def upgrade() -> None:
    for etype, domain, desc, payload_schema, entity_roles in SCHEMAS:
        op.execute(
            f"""INSERT INTO event_schemas (type, domain, description, payload_schema, entity_roles)
            VALUES ('{etype}', '{domain}', '{desc}', '{payload_schema}'::jsonb, ARRAY{entity_roles}::text[])
            ON CONFLICT (type) DO NOTHING"""
        )


def downgrade() -> None:
    types = [s[0] for s in SCHEMAS]
    op.execute(f"DELETE FROM event_schemas WHERE type IN ({','.join(repr(t) for t in types)})")
