"""Plans Router — Planning Engine CRUD endpoints (v0.2)."""
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.config import settings
from pulse.db import async_session
from pulse.models.plan import Plan, PlanTask
from pulse.services.planning_engine import (
    create_plan_skeleton,
    get_plan,
    list_plans,
    update_task_status,
    _get_active_context,
)
from pulse.models.event import Event
from pulse.models.context import Context
from pulse.models.decision_outcome import DecisionOutcome
from pulse.services.entity_index import on_event_ingested

router = APIRouter(tags=["plans"])


async def get_db() -> AsyncSession:
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


def _get_redis():
    import redis as redis_lib
    return redis_lib.from_url(settings.REDIS_URL, decode_responses=True)


@router.post("/plans")
async def create_plan(
    entity_id: UUID = Query(),
    goal: str = Query(),
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    db: AsyncSession = Depends(get_db),
):
    """Create a new Plan. Enqueues LangGraph RQ job for async generation."""
    from sqlalchemy import select as sa_select
    from rq import Queue
    from datetime import timedelta

    existing = await db.execute(
        sa_select(Plan).where(
            Plan.tenant_id == tenant_id,
            Plan.anchor_entity_id == entity_id,
            Plan.status.in_(["generating", "draft", "active"]),
        )
    )
    if existing.scalar():
        raise HTTPException(status_code=409, detail="Active plan already exists for this entity")

    q = Queue("pulse-default", connection=_get_redis())

    # If no Context exists, trigger rebuild + delay Plan generation 30s
    context = await _get_active_context(db, tenant_id, entity_id)
    if context is None:
        q.enqueue(
            "pulse.workers.rq_worker.rebuild_context_job",
            str(tenant_id), str(entity_id),
            job_timeout=120,
        )
        plan_id, mode = await create_plan_skeleton(db, tenant_id, entity_id, goal)
        await db.commit()
        # Delay the plan job 30s to give Context time to build
        q.enqueue_in(
            timedelta(seconds=30),
            "pulse.workers.rq_worker.create_plan_job",
            str(tenant_id), str(plan_id),
        )
        return {
            "plan_id": str(plan_id),
            "status": "generating",
            "context_mode": mode,
            "estimated_seconds": 45,
        }

    plan_id, mode = await create_plan_skeleton(db, tenant_id, entity_id, goal)
    await db.commit()

    # Enqueue LangGraph job immediately
    q.enqueue(
        "pulse.workers.rq_worker.create_plan_job",
        str(tenant_id), str(plan_id),
        job_timeout=180,
    )

    return {
        "plan_id": str(plan_id),
        "status": "generating",
        "context_mode": mode,
        "estimated_seconds": 45,
    }


@router.get("/plans/{plan_id}")
async def get_plan_by_id(
    plan_id: UUID,
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    db: AsyncSession = Depends(get_db),
):
    result = await get_plan(db, tenant_id, plan_id)
    if not result:
        raise HTTPException(status_code=404, detail="Plan not found")
    return result


@router.get("/plans")
async def list_plans_endpoint(
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    entity_id: UUID | None = Query(None),
    status: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    return await list_plans(db, tenant_id, entity_id, status)


@router.put("/plans/{plan_id}/activate")
async def activate_plan(
    plan_id: UUID,
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select as sa_select
    result = await db.execute(
        sa_select(Plan).where(Plan.id == plan_id, Plan.tenant_id == tenant_id)
    )
    plan = result.scalar()
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    if plan.status != "draft":
        raise HTTPException(status_code=400, detail=f"Cannot activate plan with status '{plan.status}'")

    plan.status = "active"
    plan.activated_at = datetime.now(timezone.utc)
    await db.commit()

    return {"plan_id": str(plan_id), "status": "active"}


@router.put("/plans/{plan_id}/abandon")
async def abandon_plan(
    plan_id: UUID,
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select as sa_select
    result = await db.execute(
        sa_select(Plan).where(Plan.id == plan_id, Plan.tenant_id == tenant_id)
    )
    plan = result.scalar()
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")

    plan.status = "abandoned"
    await db.commit()

    return {"plan_id": str(plan_id), "status": "abandoned"}


@router.put("/tasks/{task_id}/status")
async def update_task(
    task_id: UUID,
    status: str = Query(..., pattern="^(in_progress|done|skipped|failed)$"),
    result_note: str | None = Query(None),
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    db: AsyncSession = Depends(get_db),
):
    """M6 execution closed loop: update status → write event → stale context → decision_outcomes."""
    from sqlalchemy import select as sa_select

    # 1. Update task status
    result_data = await update_task_status(db, tenant_id, task_id, status, result_note)
    if not result_data:
        raise HTTPException(status_code=404, detail="Task not found")

    # Only write event + outcomes for terminal states
    if status not in ("done", "skipped", "failed"):
        return result_data

    # 2. Get the plan for context lookup
    task = (await db.execute(sa_select(PlanTask).where(PlanTask.id == task_id))).scalar()
    plan = (await db.execute(sa_select(Plan).where(Plan.id == task.plan_id))).scalar()

    # 3. Write Pulse Event (type: plan.task.completed)
    event = Event(
        tenant_id=tenant_id,
        occurred_at=datetime.now(timezone.utc),
        source_type="planning",
        source_id=str(task_id),
        type="plan.task.completed",
        domain="workflow",
        entities=[{"id": str(plan.anchor_entity_id), "type": "entity", "name": "", "role": "subject"}],
        payload={
            "task_id": str(task_id), "plan_id": str(plan.id),
            "status": status, "result_note": result_note,
        },
    )
    db.add(event)
    await db.flush()

    # 4. Trigger entity index update → Context stale
    from pulse.services.entity_index import on_event_ingested
    await on_event_ingested(tenant_id, event.entities, db)

    # 5. Find active Context for decision_outcomes
    ctx = (await db.execute(
        sa_select(Context).where(
            Context.tenant_id == tenant_id,
            Context.anchor_id == plan.anchor_entity_id,
            Context.status != "archived",
        ).order_by(Context.version.desc()).limit(1)
    )).scalar()

    # 6. Write decision_outcomes with metric
    outcome = DecisionOutcome(
        tenant_id=tenant_id,
        context_id=ctx.id if ctx else None,
        context_version=ctx.version if ctx else None,
        decision_type="plan.task.completion",
        outcome_signal="positive" if status == "done" else "negative",
        metric_type="task_completion",
        metric_value=1.0 if status == "done" else 0.0,
        signal_source="system",
        outcome_detail={"task_id": str(task_id), "result_note": result_note or ""},
    )
    db.add(outcome)
    await db.commit()

    return result_data
