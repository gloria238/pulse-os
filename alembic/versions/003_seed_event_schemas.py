"""Seed event_schemas registry

Revision ID: 003
Revises: 002
Create Date: 2026-07-06
"""
from typing import Sequence, Union

from alembic import op

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


SCHEMAS = [
    # GitHub
    ("github.pr.merged", "engineering", "PR 合并",
     '{"pr_number":{"type":"integer"},"repo":{"type":"string"},"author":{"type":"string"}}',
     ["person", "project"]),
    ("github.pr.opened", "engineering", "PR 开启",
     '{"pr_number":{"type":"integer"},"repo":{"type":"string"}}',
     ["person", "project"]),
    ("github.issue.closed", "engineering", "Issue 关闭",
     '{"issue_number":{"type":"integer"},"repo":{"type":"string"}}',
     ["person", "project"]),
    # News RSS
    ("news.article.published", "market", "新闻发布",
     '{"title":{"type":"string"},"url":{"type":"string"},"source":{"type":"string"}}',
     ["company", "topic", "technology"]),
    # Manual Input
    ("manual.note.created", "internal", "人工记录",
     '{"content":{"type":"string"}}',
     ["company", "person", "topic"]),
    # SalesAgent
    ("sales.lead.created", "sales", "Lead 创建",
     '{"source":{"type":"string"},"company":{"type":"string"}}',
     ["person"]),
    ("sales.lead.stage_changed", "sales", "Lead 阶段变化",
     '{"from_stage":{"type":"string"},"to_stage":{"type":"string"}}',
     ["person"]),
    ("sales.conversation.status_changed", "sales", "对话状态变化",
     '{"from_status":{"type":"string"},"to_status":{"type":"string"},"channel":{"type":"string"}}',
     ["person", "topic"]),
    ("sales.ai.call_completed", "internal", "AI 调用完成",
     '{"jobType":{"type":"string"},"success":{"type":"boolean"},"estimatedCostUSD":{"type":"number"}}',
     []),
    ("sales.workflow.started", "workflow", "Workflow 启动",
     '{"workflow_type":{"type":"string"},"external_ref_id":{"type":"string"}}',
     []),
    ("sales.workflow.step_completed", "workflow", "Workflow 步骤完成",
     '{"workflow_run_ref":{"type":"string"},"step_name":{"type":"string"},"step_order":{"type":"integer"},"status":{"type":"string"}}',
     []),
    ("sales.workflow.completed", "workflow", "Workflow 完成",
     '{"workflow_run_ref":{"type":"string"},"final_status":{"type":"string"},"outcome":{"type":"object"}}',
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
