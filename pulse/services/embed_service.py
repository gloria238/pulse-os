"""Embedding Service — SiliconFlow embedding + Qdrant indexing (v0.2 M3)."""
import structlog
import uuid as uuid_lib

from openai import AsyncOpenAI
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from sqlalchemy import text as sa_text

from pulse.config import settings
from pulse.db import async_session

log = structlog.get_logger()
COLLECTION_NAME = "pulse_events"


def _get_embed_client() -> AsyncOpenAI:
    return AsyncOpenAI(api_key=settings.EMBEDDING_API_KEY, base_url=settings.EMBEDDING_BASE_URL)


def _get_qdrant() -> AsyncQdrantClient:
    return AsyncQdrantClient(url=settings.QDRANT_URL)


async def ensure_collection():
    """Ensure Qdrant collection exists. Call once at startup."""
    qdrant = _get_qdrant()
    collections = await qdrant.get_collections()
    names = [c.name for c in collections.collections]
    if COLLECTION_NAME not in names:
        await qdrant.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(
                size=settings.EMBEDDING_DIMENSIONS,
                distance=Distance.COSINE,
            ),
        )
        log.info("qdrant.collection.created", name=COLLECTION_NAME)
    else:
        log.info("qdrant.collection.exists", name=COLLECTION_NAME)


async def embed_event(tenant_id: str, event_id: str, text: str) -> None:
    """Generate embedding, upsert Qdrant, write event_embeddings tracking table."""
    client = _get_embed_client()

    resp = await client.embeddings.create(
        model=settings.EMBEDDING_MODEL,
        input=[text],
        encoding_format="float",
        extra_body={"dimensions": settings.EMBEDDING_DIMENSIONS},
    )
    vector = resp.data[0].embedding
    log.info("embed.generated", event_id=event_id, dim=len(vector))

    qdrant = _get_qdrant()
    await qdrant.upsert(
        collection_name=COLLECTION_NAME,
        points=[
            PointStruct(
                id=str(uuid_lib.UUID(event_id)),
                vector=vector,
                payload={"tenant_id": tenant_id, "event_id": event_id},
            )
        ],
    )

    async with async_session() as db:
        await db.execute(
            sa_text("""
                INSERT INTO event_embeddings (event_id, embedding_model, tenant_id)
                VALUES (:event_id, :model, :tenant_id)
                ON CONFLICT (event_id, embedding_model)
                DO UPDATE SET indexed_at = NOW()
            """),
            {"event_id": event_id, "model": settings.EMBEDDING_MODEL, "tenant_id": tenant_id},
        )
        await db.commit()
    log.info("embed.indexed", event_id=event_id)
