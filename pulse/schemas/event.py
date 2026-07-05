from datetime import datetime
from uuid import UUID, uuid4
from typing import Optional, Literal

from pydantic import BaseModel, Field

from pulse.config import settings


class IngestRequest(BaseModel):
    tenant_id: UUID = Field(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID))
    source_id: Optional[str] = None
    occurred_at: datetime
    type: str
    payload: dict
    entities: list[dict] = Field(default_factory=list)


class IngestResponse(BaseModel):
    raw_event_id: UUID
    event_id: Optional[UUID] = None
    status: Literal["created", "duplicate"]


class EventSummary(BaseModel):
    id: UUID
    type: str
    domain: str
    occurred_at: datetime
    ingested_at: datetime
    source_type: str

    class Config:
        from_attributes = True


class EventDetail(EventSummary):
    tenant_id: UUID
    schema_version: int
    source_id: Optional[str] = None
    raw_event_id: Optional[UUID] = None
    entities: list
    payload: dict
    metadata: dict

    class Config:
        from_attributes = True
