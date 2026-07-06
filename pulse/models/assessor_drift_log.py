"""AssessorDriftLog — Loop 2 drift detection log (v0.2)."""
import uuid
from datetime import datetime

from sqlalchemy import String, Integer, Numeric, Boolean, DateTime, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from pulse.db import Base


class AssessorDriftLog(Base):
    __tablename__ = "assessor_drift_log"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    assessor_version: Mapped[str] = mapped_column(String(50), nullable=False)
    decision_type: Mapped[str] = mapped_column(String(100), nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    total_signals: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    human_override_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    drift_rate: Mapped[float] = mapped_column(Numeric(5, 4), nullable=False, default=0)
    alert_threshold: Mapped[float] = mapped_column(Numeric(5, 4), nullable=False, default=0.30)
    is_alert: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    __table_args__ = (
        Index("idx_drift_log_tenant_assessor", "tenant_id", "assessor_version", "period_start"),
        Index("idx_drift_log_alerts", "tenant_id", "is_alert"),
    )