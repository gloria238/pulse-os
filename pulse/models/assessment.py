import uuid
from datetime import datetime

from sqlalchemy import String, DateTime, ForeignKey, Numeric, Text, CheckConstraint, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from pulse.db import Base


class Assessment(Base):
    __tablename__ = "assessments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("events.id"), nullable=False)
    assessor_type: Mapped[str] = mapped_column(String(20), nullable=False)
    assessor_id: Mapped[str] = mapped_column(String(255), nullable=False)
    assessor_version: Mapped[str] = mapped_column(String(50), nullable=False)
    assessment_type: Mapped[str] = mapped_column(String(50), nullable=False)
    score: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    __table_args__ = (
        CheckConstraint("score >= 0 AND score <= 1", name="ck_assessments_score_range"),
        CheckConstraint(
            "assessor_type IN ('system','rule','ai','human')", name="ck_assessments_assessor_type"
        ),
        Index("idx_assessments_tenant_event", "tenant_id", "event_id"),
        Index("idx_assessments_type_assessor", "assessment_type", "assessor_type", "assessed_at"),
    )
