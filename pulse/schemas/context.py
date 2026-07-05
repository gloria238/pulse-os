from datetime import datetime
from uuid import UUID
from typing import Optional, Literal

from pydantic import BaseModel


class ContextDetail(BaseModel):
    id: UUID
    tenant_id: UUID
    anchor_type: str
    anchor_id: UUID
    status: str
    summary: Optional[str] = None
    key_entities: list = []
    timeline: list = []
    based_on_event_ids: list = []
    based_on_assessment_ids: list = []
    generated_at: datetime
    valid_until: Optional[datetime] = None
    version: int

    class Config:
        from_attributes = True


class ContextResponse(BaseModel):
    status: Literal["fresh", "stale", "rebuilding", "building"]
    context: Optional[ContextDetail] = None
    eta_seconds: Optional[int] = None


class RebuildResponse(BaseModel):
    job_id: str
    status: Literal["queued"]
