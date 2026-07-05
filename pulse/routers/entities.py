"""Entities Router — CRUD for entities."""

from uuid import UUID
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.db import async_session
from pulse.models.entity import Entity
from pulse.config import settings

router = APIRouter(tags=["entities"])


async def get_db() -> AsyncSession:
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


@router.get("/entities")
async def list_entities(
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    type: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    q = select(Entity).where(Entity.tenant_id == tenant_id)
    if type:
        q = q.where(Entity.type == type)
    q = q.order_by(Entity.updated_at.desc()).limit(200)
    result = await db.execute(q)
    entities = result.scalars().all()
    return [
        {
            "id": str(e.id),
            "type": e.type,
            "name": e.name,
            "aliases": e.aliases,
            "created_at": e.created_at.isoformat(),
            "updated_at": e.updated_at.isoformat(),
        }
        for e in entities
    ]


@router.get("/entities/{entity_id}")
async def get_entity(
    entity_id: UUID,
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Entity).where(Entity.id == entity_id, Entity.tenant_id == tenant_id)
    )
    entity = result.scalar()
    if not entity:
        return {"detail": "Not found"}, 404
    return {
        "id": str(entity.id),
        "type": entity.type,
        "name": entity.name,
        "aliases": entity.aliases,
        "attributes": entity.attributes,
        "created_at": entity.created_at.isoformat(),
        "updated_at": entity.updated_at.isoformat(),
    }


@router.post("/entities")
async def create_entity(
    name: str,
    type: str = "person",
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    aliases: list[str] = [],
    attributes: dict = {},
    db: AsyncSession = Depends(get_db),
):
    entity = Entity(
        tenant_id=tenant_id,
        type=type,
        name=name,
        aliases=aliases,
        attributes=attributes,
    )
    db.add(entity)
    await db.commit()
    await db.refresh(entity)
    return {
        "id": str(entity.id),
        "type": entity.type,
        "name": entity.name,
        "aliases": entity.aliases,
        "attributes": entity.attributes,
    }
