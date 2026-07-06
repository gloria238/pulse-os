"""Search Router — Semantic search + similar entities via Qdrant (v0.2 M3)."""
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text

from pulse.config import settings
from pulse.db import async_session
from pulse.models.event import Event
from pulse.services.embed_service import _get_embed_client, _get_qdrant, COLLECTION_NAME

router = APIRouter(tags=["search"])


async def get_db() -> AsyncSession:
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


@router.get("/events/semantic-search")
async def semantic_search(
    q: str = Query(..., min_length=1),
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    limit: int = Query(10, le=50),
    db: AsyncSession = Depends(get_db),
):
    """Semantic search over events. Tenant-isolated via Qdrant filter."""
    client = _get_embed_client()
    resp = await client.embeddings.create(
        model=settings.EMBEDDING_MODEL,
        input=[q],
        encoding_format="float",
        extra_body={"dimensions": settings.EMBEDDING_DIMENSIONS},
    )
    query_vector = resp.data[0].embedding

    qdrant = _get_qdrant()
    hits = await qdrant.search(
        collection_name=COLLECTION_NAME,
        query_vector=query_vector,
        query_filter={"must": [{"key": "tenant_id", "match": {"value": str(tenant_id)}}]},
        limit=limit,
        with_payload=True,
    )

    if not hits:
        return {"results": []}

    event_ids = [h.payload["event_id"] for h in hits]
    scores = {h.payload["event_id"]: h.score for h in hits}

    result = await db.execute(
        select(Event).where(Event.id.in_(event_ids), Event.tenant_id == tenant_id)
    )
    events = {str(e.id): e for e in result.scalars().all()}

    results = []
    for event_id in event_ids:
        e = events.get(event_id)
        if not e:
            continue
        results.append({
            "event_id": event_id,
            "score": round(scores.get(event_id, 0), 4),
            "type": e.type,
            "domain": e.domain,
            "occurred_at": e.occurred_at.isoformat(),
            "payload_summary": str(e.payload)[:200],
        })

    return {"results": results}


@router.get("/entities/{entity_id}/similar")
async def similar_entities(
    entity_id: str,
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    limit: int = Query(5, le=20),
    db: AsyncSession = Depends(get_db),
):
    """Find semantically similar entities by averaging event vectors."""
    result = await db.execute(
        text("""
            SELECT e.id::text
            FROM events e
            JOIN event_embeddings ee ON ee.event_id = e.id
            WHERE e.tenant_id = :tenant_id
              AND e.entities @> :entity_ref
            ORDER BY e.occurred_at DESC
            LIMIT 5
        """),
        {"tenant_id": str(tenant_id), "entity_ref": f'[{{"id": "{entity_id}"}}]'},
    )
    event_ids = [row[0] for row in result.fetchall()]

    if not event_ids:
        return {"similar_entities": []}

    qdrant = _get_qdrant()

    vectors = []
    for eid in event_ids:
        points = await qdrant.retrieve(collection_name=COLLECTION_NAME, ids=[eid], with_vectors=True)
        if points:
            vectors.append(points[0].vector)

    if not vectors:
        return {"similar_entities": []}

    import numpy as np
    avg_vector = np.mean(vectors, axis=0).tolist()

    hits = await qdrant.search(
        collection_name=COLLECTION_NAME,
        query_vector=avg_vector,
        query_filter={"must": [{"key": "tenant_id", "match": {"value": str(tenant_id)}}]},
        limit=limit * 3,
        with_payload=True,
    )

    seen_entities = set()
    similar = []
    for hit in hits:
        eid = hit.payload.get("event_id")
        ev_result = await db.execute(select(Event).where(Event.id == eid, Event.tenant_id == tenant_id))
        ev = ev_result.scalar()
        if not ev:
            continue
        for ref in (ev.entities or []):
            rid = ref.get("id")
            if rid and rid != entity_id and rid not in seen_entities:
                seen_entities.add(rid)
                similar.append({"entity_id": rid, "score": round(hit.score, 4)})
                if len(similar) >= limit:
                    break
        if len(similar) >= limit:
            break

    return {"similar_entities": similar}
