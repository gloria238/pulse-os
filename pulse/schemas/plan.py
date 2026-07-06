"""Plan schemas — Pydantic request/response models for Planning Engine."""
from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class PlanCreate(BaseModel):
    tenant_id: Optional[UUID] = None
    entity_id: UUID
    goal: str = Field(..., min_length=1, max_length=5000)


class PlanResponse(BaseModel):
    id: str
    tenant_id: str
    anchor_entity_id: str
    context_id: str | None = None
    context_version: int | None = None
    goal: str
    sub_goals: list[dict] = []
    status: str  # generating | draft | active | completed | abandoned
    overall_confidence: float | None = None
    generated_at: str
    activated_at: str | None = None
    completed_at: str | None = None
    tasks: list["TaskResponse"] = []
    estimated_seconds: int | None = None  # generating status only


class PlanListResponse(BaseModel):
    id: str
    anchor_entity_id: str
    goal: str
    status: str
    generated_at: str
    task_count: int = 0
    tasks_done: int = 0


class TaskResponse(BaseModel):
    id: str
    plan_id: str
    title: str
    description: str | None = None
    priority_score: float
    confidence_score: float
    step_order: int
    dependencies: list[str] = []
    assigned_processor: str | None = None
    estimated_effort: str | None = None
    status: str  # pending | in_progress | done | skipped | failed
    started_at: str | None = None
    completed_at: str | None = None


class TaskUpdate(BaseModel):
    status: str = Field(..., pattern="^(in_progress|done|skipped|failed)$")
    result_note: Optional[str] = None
