"""RQ Worker — async job handlers for post-ingestion processing.

Jobs dispatched from routers/ingest.py and routers/contexts.py.
Each handler manages its own DB session.
"""

import asyncio
import structlog
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.db import async_session
from pulse.models.event import Event
from pulse.services.assessment_engine import run_assessments, batch_write_assessments
from pulse.services.entity_index import on_event_ingested
from pulse.services.workflow_projector import on_workflow_event
from pulse.services.context_compiler import (
    rebuild_context as do_rebuild_context,
    try_acquire_lock,
    release_lock,
)

log = structlog.get_logger()


def process_event_async(tenant_id_str: str, event_id_str: str) -> None:
    """RQ entrypoint — runs async processing inside a sync wrapper."""
    asyncio.run(_process_event_async(tenant_id_str, event_id_str))


async def _process_event_async(tenant_id_str: str, event_id_str: str) -> None:
    tenant_id = UUID(tenant_id_str)
    event_id = UUID(event_id_str)

    async with async_session() as db:
        event = await db.get(Event, event_id)
        if not event:
            log.error("worker.event_not_found", event_id=event_id_str)
            return

        async with db.begin():
            # 1. Entity index update + stale marking
            await on_event_ingested(tenant_id, event.entities, db)

            # 2. Run assessments (system + AI)
            assessments = await run_assessments(
                tenant_id, event.id, event.type, event.source_type, event.payload
            )
            await batch_write_assessments(db, assessments)

            # 3. Workflow projection (if applicable)
            if ".workflow." in event.type:
                await on_workflow_event(tenant_id, event, db)

        log.info(
            "worker.event_processed",
            tenant_id=tenant_id_str,
            event_id=event_id_str,
            event_type=event.type,
            assessment_count=len(assessments),
        )


def rebuild_context_job(tenant_id_str: str, entity_id_str: str) -> None:
    """RQ entrypoint — rebuild context for an entity."""
    asyncio.run(_rebuild_context_job(tenant_id_str, entity_id_str))


async def _rebuild_context_job(tenant_id_str: str, entity_id_str: str) -> None:
    tenant_id = UUID(tenant_id_str)
    entity_id = UUID(entity_id_str)

    # Acquire Redis lock — skip if already rebuilding
    acquired = try_acquire_lock(tenant_id, entity_id)
    if not acquired:
        log.warning(
            "context.rebuild.skipped",
            tenant_id=tenant_id_str,
            entity_id=entity_id_str,
            reason="lock_not_acquired",
        )
        return

    try:
        async with async_session() as db:
            async with db.begin():
                await do_rebuild_context(tenant_id, entity_id, db)
    except Exception as e:
        log.error(
            "context.rebuild.failed",
            tenant_id=tenant_id_str,
            entity_id=entity_id_str,
            error=str(e),
        )
    finally:
        release_lock(tenant_id, entity_id)


def create_plan_job(tenant_id_str: str, plan_id_str: str) -> None:
    """RQ entrypoint — run LangGraph planning graph.
    Timeout is handled by asyncio.wait_for inside _run_planning_graph (120s).
    On timeout/error, the plan is marked 'abandoned' so the unique index is freed.
    """
    from pulse.services.planning_engine import _run_planning_graph
    asyncio.run(_run_planning_graph(tenant_id_str, plan_id_str))
