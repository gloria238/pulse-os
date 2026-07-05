"""Workflows & Schema Registry Routers — read-only APIs for WorkflowRuns and EventSchemas."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.db import async_session
from pulse.models.workflow_run import WorkflowRun, WorkflowStep
from pulse.models.event_schema import EventSchema
from pulse.config import settings

router = APIRouter(tags=["workflows"])


async def get_db() -> AsyncSession:
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


# ── Workflows ──────────────────────────────────────────

@router.get("/workflows")
async def list_workflows(
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    workflow_type: str = Query(None),
    status: str = Query(None),
    db: AsyncSession = Depends(get_db),
):
    q = select(WorkflowRun).where(WorkflowRun.tenant_id == tenant_id)
    if workflow_type:
        q = q.where(WorkflowRun.workflow_type == workflow_type)
    if status:
        q = q.where(WorkflowRun.status == status)
    q = q.order_by(WorkflowRun.started_at.desc()).limit(100)

    result = await db.execute(q)
    runs = result.scalars().all()
    return [
        {
            "id": str(r.id),
            "tenant_id": str(r.tenant_id),
            "workflow_type": r.workflow_type,
            "processor_id": r.processor_id,
            "external_ref_id": r.external_ref_id,
            "status": r.status,
            "started_at": r.started_at.isoformat(),
            "ended_at": r.ended_at.isoformat() if r.ended_at else None,
            "outcome": r.outcome,
            "based_on_event_ids": [str(e) for e in r.based_on_event_ids],
        }
        for r in runs
    ]


@router.get("/workflows/{run_id}")
async def get_workflow(run_id: UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(WorkflowRun).where(WorkflowRun.id == run_id))
    run = result.scalar()
    if not run:
        return {"detail": "Not found"}, 404

    steps_result = await db.execute(
        select(WorkflowStep)
        .where(WorkflowStep.workflow_run_id == run_id)
        .order_by(WorkflowStep.step_order)
    )
    steps = steps_result.scalars().all()

    return {
        "id": str(run.id),
        "tenant_id": str(run.tenant_id),
        "workflow_type": run.workflow_type,
        "processor_id": run.processor_id,
        "external_ref_id": run.external_ref_id,
        "status": run.status,
        "started_at": run.started_at.isoformat(),
        "ended_at": run.ended_at.isoformat() if run.ended_at else None,
        "outcome": run.outcome,
        "based_on_event_ids": [str(e) for e in run.based_on_event_ids],
        "steps": [
            {
                "id": str(s.id),
                "step_name": s.step_name,
                "step_order": s.step_order,
                "status": s.status,
                "started_at": s.started_at.isoformat() if s.started_at else None,
                "ended_at": s.ended_at.isoformat() if s.ended_at else None,
                "event_id": str(s.event_id) if s.event_id else None,
            }
            for s in steps
        ],
    }


# ── Schema Registry ────────────────────────────────────

schema_router = APIRouter(tags=["schemas"])


@schema_router.get("/schemas")
async def list_schemas(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(EventSchema).where(EventSchema.deprecated == False).order_by(EventSchema.domain, EventSchema.type)
    )
    schemas = result.scalars().all()
    return [
        {
            "type": s.type,
            "domain": s.domain,
            "version": s.version,
            "description": s.description,
            "payload_schema": s.payload_schema,
            "entity_roles": s.entity_roles,
            "deprecated": s.deprecated,
        }
        for s in schemas
    ]


@schema_router.get("/schemas/{schema_type}")
async def get_schema(schema_type: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(EventSchema).where(EventSchema.type == schema_type))
    schema = result.scalar()
    if not schema:
        return {"detail": "Not found"}, 404
    return {
        "type": schema.type,
        "domain": schema.domain,
        "version": schema.version,
        "description": schema.description,
        "payload_schema": schema.payload_schema,
        "entity_roles": schema.entity_roles,
        "deprecated": schema.deprecated,
    }
