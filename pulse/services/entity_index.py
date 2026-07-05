"""Entity Index — updates entity_context_index and marks contexts stale on new events."""

import structlog
from uuid import UUID

from sqlalchemy import update, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pulse.models.entity_context_index import EntityContextIndex
from pulse.models.context import Context

log = structlog.get_logger()


async def on_event_ingested(tenant_id: UUID, event_entities: list[dict], db: AsyncSession) -> None:
    """After event ingestion:
    1. Upsert entity_context_index entries
    2. Mark each entity's fresh Context as stale
    """
    if not event_entities:
        return

    for entity_ref in event_entities:
        try:
            entity_id = UUID(entity_ref["id"])
        except (KeyError, ValueError):
            continue

        # 1. Placeholder upsert — context_id will be set when context is rebuilt.
        #    entity_context_index serves as a "this entity has new events" flag.
        stmt = pg_insert(EntityContextIndex).values(
            tenant_id=tenant_id,
            entity_id=entity_id,
            context_id=UUID("00000000-0000-0000-0000-000000000000"),  # placeholder
        ).on_conflict_do_update(
            constraint="entity_context_index_pkey",
            set_={"updated_at": None},  # trigger NOW() default
        )
        await db.execute(stmt)

        # 2. Mark fresh context as stale
        result = await db.execute(
            update(Context)
            .where(
                and_(
                    Context.tenant_id == tenant_id,
                    Context.anchor_type == "entity",
                    Context.anchor_id == entity_id,
                    Context.status == "fresh",
                )
            )
            .values(status="stale")
        )
        if result.rowcount and result.rowcount > 0:
            log.info(
                "context.marked_stale",
                tenant_id=str(tenant_id),
                entity_id=str(entity_id),
            )
