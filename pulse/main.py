"""Pulse OS — FastAPI application entrypoint (v0.2)."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from pulse.routers import health, ingest, entities, contexts, outcomes, workflows, plans, ws, analytics, search


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    from pulse.db import engine
    from pulse.services.ws_manager import connection_manager

    # Launch Redis Pub/Sub subscriber for WebSocket relay
    asyncio.create_task(connection_manager.subscribe_redis())

    # v0.2 M3: Ensure Qdrant collection exists
    from pulse.services.embed_service import ensure_collection
    asyncio.create_task(ensure_collection())

    yield
    # Shutdown
    await engine.dispose()


app = FastAPI(
    title="Pulse OS",
    version="0.2.0",
    lifespan=lifespan,
)

# CORS — allow frontend dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(health.router)
app.include_router(ingest.router)
app.include_router(entities.router)
app.include_router(contexts.router)
app.include_router(outcomes.router)
app.include_router(workflows.router)
app.include_router(workflows.schema_router)
app.include_router(plans.router)     # v0.2
app.include_router(ws.router)        # v0.2
app.include_router(analytics.router)  # v0.2
app.include_router(search.router)     # v0.2 M3
