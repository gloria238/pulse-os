from datetime import datetime

from sqlalchemy import String, Text, DateTime, Boolean
from sqlalchemy.dialects.postgresql import JSONB, ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from pulse.db import Base


class EventSchema(Base):
    __tablename__ = "event_schemas"

    type: Mapped[str] = mapped_column(String(100), primary_key=True)
    domain: Mapped[str] = mapped_column(String(50), nullable=False)
    version: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0.0")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_schema: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    entity_roles: Mapped[list] = mapped_column(ARRAY(String), default=list)
    deprecated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
