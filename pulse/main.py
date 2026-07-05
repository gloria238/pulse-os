"""Pulse OS — FastAPI application entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from pulse.routers import health, ingest, entities, contexts, outcomes, workflows


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    from pulse.db import engine
    yield
    # Shutdown
    await engine.dispose()


app = FastAPI(
    title="Pulse OS",
    version="0.1.1",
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
