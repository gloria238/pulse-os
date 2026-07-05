"""Contexts Router — GET/POST for entity context summaries with cold-start logic."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.db import async_session
from pulse.models.context import Context
from pulse.models.entity import Entity
from pulse.config import settings
from pulse.schemas.context import ContextResponse, ContextDetail, RebuildResponse
from pulse.services.context_compiler import rebuild_context as do_rebuild_context

router = APIRouter(tags=["contexts"])


def _get_redis():
    import redis as redis_lib
    return redis_lib.from_url(settings.REDIS_URL, decode_responses=True)


def _enqueue_rebuild(tenant_id: str, entity_id: str, priority: str = "normal") -> str:
    from rq import Queue
    q = Queue("pulse-default", connection=_get_redis())
    job = q.enqueue(
        "pulse.workers.rq_worker.rebuild_context_job",
        tenant_id,
        entity_id,
        job_timeout=120,
    )
    return job.id


async def get_db() -> AsyncSession:
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


def _context_to_detail(context: Context) -> dict:
    return {
        "id": str(context.id),
        "tenant_id": str(context.tenant_id),
        "anchor_type": context.anchor_type,
        "anchor_id": str(context.anchor_id),
        "status": context.status,
        "summary": context.summary,
        "key_entities": context.key_entities,
        "timeline": context.timeline,
        "based_on_event_ids": [str(e) for e in context.based_on_event_ids],
        "based_on_assessment_ids": [str(a) for a in context.based_on_assessment_ids],
        "generated_at": context.generated_at.isoformat(),
        "valid_until": context.valid_until.isoformat() if context.valid_until else None,
        "version": context.version,
    }


@router.get("/contexts/{entity_id}")
async def get_context(
    entity_id: UUID,
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    db: AsyncSession = Depends(get_db),
):
    # Check entity exists
    entity_result = await db.execute(
        select(Entity).where(Entity.id == entity_id, Entity.tenant_id == tenant_id)
    )
    if not entity_result.scalar():
        raise HTTPException(status_code=404, detail="Entity not found")

    # Find active context
    result = await db.execute(
        select(Context).where(
            and_(
                Context.tenant_id == tenant_id,
                Context.anchor_type == "entity",
                Context.anchor_id == entity_id,
                Context.status != "archived",
            )
        ).order_by(Context.generated_at.desc()).limit(1)
    )
    context = result.scalar()

    if context is None:
        # First request: return "building", trigger async rebuild
        _enqueue_rebuild(str(tenant_id), str(entity_id), priority="high")
        return ContextResponse(status="building", context=None, eta_seconds=30)

    if context.status == "stale":
        # Return stale version, trigger rebuild in background
        _enqueue_rebuild(str(tenant_id), str(entity_id), priority="normal")
        return ContextResponse(
            status="stale",
            context=_context_to_detail(context),
        )

    # fresh or rebuilding — return as-is
    status = context.status
    if status == "rebuilding":
        status = "rebuilding"
    return ContextResponse(
        status=status,
        context=_context_to_detail(context),
    )


@router.post("/contexts/{entity_id}/rebuild", response_model=RebuildResponse)
async def trigger_rebuild(
    entity_id: UUID,
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    db: AsyncSession = Depends(get_db),
):
    job_id = _enqueue_rebuild(str(tenant_id), str(entity_id), priority="high")
    return RebuildResponse(job_id=job_id, status="queued")
