import uuid
from datetime import datetime

from sqlalchemy import String, DateTime, ForeignKey, Integer, CheckConstraint, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from pulse.db import Base


class WorkflowRun(Base):
    __tablename__ = "workflow_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    workflow_type: Mapped[str] = mapped_column(String(100), nullable=False)
    processor_id: Mapped[str] = mapped_column(String(50), nullable=False)
    external_ref_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="running")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    outcome: Mapped[dict] = mapped_column(JSONB, default=dict)
    based_on_event_ids: Mapped[list] = mapped_column(ARRAY(UUID), default=list)

    __table_args__ = (
        CheckConstraint(
            "status IN ('running','completed','failed','abandoned')",
            name="ck_workflow_runs_status",
        ),
        Index("idx_workflow_runs_tenant", "tenant_id", "workflow_type", "status"),
        Index("idx_workflow_runs_extref", "processor_id", "external_ref_id"),
    )


class WorkflowStep(Base):
    __tablename__ = "workflow_steps"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workflow_run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("workflow_runs.id"), nullable=False)
    step_name: Mapped[str] = mapped_column(String(100), nullable=False)
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    event_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','running','completed','failed','skipped')",
            name="ck_workflow_steps_status",
        ),
        Index("idx_workflow_steps_run", "workflow_run_id", "step_order"),
    )
