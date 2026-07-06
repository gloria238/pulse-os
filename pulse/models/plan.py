"""Plan and PlanTask — Planning Engine models (v0.2)."""
import uuid
from datetime import datetime

from sqlalchemy import String, Text, Numeric, DateTime, ForeignKey, Integer, CheckConstraint, Index, text
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from pulse.db import Base


class Plan(Base):
    __tablename__ = "plans"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    anchor_entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("entities.id"), nullable=False)
    context_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("contexts.id"), nullable=True)
    context_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    goal: Mapped[str] = mapped_column(Text, nullable=False)
    sub_goals: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="generating")
    overall_confidence: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    based_on_event_ids: Mapped[list] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)

    __table_args__ = (
        CheckConstraint(
            "status IN ('generating','draft','active','completed','abandoned')",
            name="ck_plans_status",
        ),
        Index("idx_plans_tenant_entity", "tenant_id", "anchor_entity_id", "status"),
        Index("idx_plans_context", "context_id"),
        Index(
            "idx_plans_entity_active",
            "tenant_id",
            "anchor_entity_id",
            unique=True,
            postgresql_where=(text("status IN ('generating','draft','active')")),
        ),
    )


class PlanTask(Base):
    __tablename__ = "plan_tasks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("plans.id"), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority_score: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False, default=0.5)
    confidence_score: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False, default=0.5)
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    dependencies: Mapped[list] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    assigned_processor: Mapped[str | None] = mapped_column(String(50), nullable=True)
    estimated_effort: Mapped[str | None] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    execution_event_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("events.id"), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','in_progress','done','skipped','failed')",
            name="ck_plan_tasks_status",
        ),
        Index("idx_plan_tasks_plan", "plan_id", "step_order"),
        Index("idx_plan_tasks_tenant", "tenant_id", "status"),
        Index(
            "idx_plan_tasks_processor",
            "assigned_processor",
            "status",
            postgresql_where=(text("assigned_processor IS NOT NULL")),
        ),
    )
