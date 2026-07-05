import uuid
from datetime import datetime

from sqlalchemy import String, DateTime, Text, Integer, CheckConstraint, Index, text
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from pulse.db import Base


class Context(Base):
    __tablename__ = "contexts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    anchor_type: Mapped[str] = mapped_column(String(20), nullable=False)
    anchor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="fresh")
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_entities: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    timeline: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    based_on_event_ids: Mapped[list] = mapped_column(ARRAY(UUID), default=list)
    based_on_assessment_ids: Mapped[list] = mapped_column(ARRAY(UUID), default=list)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __table_args__ = (
        CheckConstraint("anchor_type IN ('entity','topic')", name="ck_contexts_anchor_type"),
        CheckConstraint(
            "status IN ('fresh','stale','rebuilding','archived')", name="ck_contexts_status"
        ),
        Index("idx_contexts_tenant_anchor", "tenant_id", "anchor_type", "anchor_id"),
        Index("idx_contexts_status", "status"),
        Index(
            "idx_contexts_anchor_active",
            "tenant_id",
            "anchor_type",
            "anchor_id",
            unique=True,
            postgresql_where=(text("status != 'archived'")),
        ),
    )
