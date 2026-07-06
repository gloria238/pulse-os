"""Event Ingestion Router — POST /webhook/{source_type}

Handles the core ingestion pipeline:
1. Write raw_events (dedup via source_id)
2. Validate type against event_schemas
3. Normalize payload
4. Write events (same transaction)
5. Enqueue async work: entity index update + assessments
"""

import structlog
from datetime import datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pulse.db import async_session
from pulse.models.raw_event import RawEvent
from pulse.models.event import Event
from pulse.models.event_schema import EventSchema
from pulse.schemas.event import IngestRequest, IngestResponse
from pulse.services.normalizer import normalize
from rq import Queue

log = structlog.get_logger()
router = APIRouter(tags=["ingestion"])


def _get_redis():
    import redis as redis_lib
    from pulse.config import settings
    return redis_lib.from_url(settings.REDIS_URL, decode_responses=True)


def _enqueue_rq(job_name: str, *args, **kwargs) -> str:
    """Enqueue a job to RQ. Returns job id."""
    from rq import Queue
    from pulse.config import settings
    q = Queue("pulse-default", connection=_get_redis())
    job = q.enqueue(job_name, *args, **kwargs)
    return job.id


async def get_db() -> AsyncSession:
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


@router.post("/webhook/{source_type}", response_model=IngestResponse, status_code=202)
async def ingest_event(source_type: str, req: IngestRequest):
    async with async_session() as db:
        async with db.begin():
            # 1. Write raw_event (dedup)
            insert_stmt = pg_insert(RawEvent).values(
                tenant_id=req.tenant_id,
                source_type=source_type,
                source_id=req.source_id,
                raw_payload=req.payload,
            )
            if req.source_id:
                insert_stmt = insert_stmt.on_conflict_do_nothing()

            result = await db.execute(insert_stmt.returning(RawEvent.id))

            try:
                raw_event_id = result.scalar_one()
            except Exception:
                # Duplicate — no new row inserted
                log.info(
                    "event.duplicate",
                    tenant_id=str(req.tenant_id),
                    source_type=source_type,
                    source_id=req.source_id,
                )
                return IngestResponse(
                    raw_event_id=uuid4(),  # placeholder
                    event_id=None,
                    status="duplicate",
                )

            # 2. Validate type against schema registry
            schema_result = await db.execute(
                select(EventSchema).where(
                    EventSchema.type == req.type,
                    EventSchema.deprecated == False,
                )
            )
            event_schema = schema_result.scalar()
            if not event_schema:
                raise HTTPException(
                    status_code=422,
                    detail=f"Event type '{req.type}' not found in schema registry",
                )

            # 3. Normalize payload
            normalized_payload = await normalize(source_type, req.type, req.payload)

            # 4. Write event
            event = Event(
                tenant_id=req.tenant_id,
                occurred_at=req.occurred_at,
                source_type=source_type,
                source_id=req.source_id,
                raw_event_id=raw_event_id,
                type=req.type,
                domain=event_schema.domain,
                entities=req.entities,
                payload=normalized_payload,
            )
            db.add(event)
            await db.flush()

            event_id = event.id

        # Transaction committed — enqueue async work
        try:
            _enqueue_rq(
                "pulse.workers.rq_worker.process_event_async",
                str(req.tenant_id),
                str(event_id),
            )
        except Exception as e:
            log.warning("enqueue.failed", event_id=str(event_id), error=str(e))

        # v0.2 M3: Enqueue embedding job
        try:
            embed_text = f"{event.type} {str(event.payload)[:500]}"
            q = Queue("pulse-default", connection=_get_redis())
            q.enqueue(
                "pulse.workers.embed_worker.embed_event_job",
                str(req.tenant_id),
                str(event_id),
                embed_text,
                job_timeout=60,
            )
        except Exception as e:
            log.warning("embed.enqueue.failed", event_id=str(event_id), error=str(e))

        log.info(
            "event.ingested",
            tenant_id=str(req.tenant_id),
            event_id=str(event_id),
            event_type=req.type,
            source_type=source_type,
        )

    return IngestResponse(
        raw_event_id=raw_event_id,
        event_id=event_id,
        status="created",
    )
