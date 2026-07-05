from datetime import datetime
from uuid import UUID
from typing import Optional, Literal

from pydantic import BaseModel


class OutcomeCreate(BaseModel):
    tenant_id: Optional[UUID] = None
    context_id: UUID
    context_version: int
    decision_type: str
    outcome_signal: Literal["positive", "negative", "neutral", "pending"]
    outcome_detail: dict = {}
    signal_source: Literal["human", "system", "rule"] = "human"


class OutcomeResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    context_id: UUID
    context_version: int
    assessor_version: Optional[str] = None
    decision_type: str
    outcome_signal: str
    outcome_detail: dict
    signaled_at: datetime
    signal_source: str

    class Config:
        from_attributes = True
