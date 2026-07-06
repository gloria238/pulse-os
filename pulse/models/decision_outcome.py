import uuid
from datetime import datetime

from sqlalchemy import String, DateTime, ForeignKey, Integer, Numeric, CheckConstraint, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pulse.db import Base


class DecisionOutcome(Base):
    __tablename__ = "decision_outcomes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    context_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("contexts.id"), nullable=True)
    context_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    assessor_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    decision_type: Mapped[str] = mapped_column(String(100), nullable=False)
    outcome_signal: Mapped[str] = mapped_column(String(20), nullable=False)
    outcome_detail: Mapped[dict] = mapped_column(JSONB, default=dict)
    signaled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    signal_source: Mapped[str] = mapped_column(String(20), nullable=False)
    # v0.2 metric columns
    metric_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    metric_value: Mapped[float | None] = mapped_column(Numeric(12, 4), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "outcome_signal IN ('positive','negative','neutral','pending')",
            name="ck_outcomes_signal",
        ),
        CheckConstraint(
            "signal_source IN ('human','system','rule')", name="ck_outcomes_source"
        ),
        Index("idx_outcomes_context", "context_id"),
        Index("idx_outcomes_tenant_type", "tenant_id", "decision_type", "signaled_at"),
        Index("idx_outcomes_assessor_ver", "assessor_version", "outcome_signal"),
        Index("idx_outcomes_metric_type", "tenant_id", "metric_type", "signaled_at"),
    )
