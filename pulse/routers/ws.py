"""WebSocket endpoints for Plan progress + Context status (v0.2)."""
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query

from pulse.config import settings
from pulse.services.ws_manager import connection_manager

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/plans/{plan_id}")
async def ws_plan_progress(
    websocket: WebSocket,
    plan_id: str,
    tenant_id: str = Query(default=settings.DEFAULT_TENANT_ID),
):
    await connection_manager.connect_plan(plan_id, websocket)
    try:
        while True:
            # Keep connection alive, wait for client messages (ignore)
            await websocket.receive_text()
    except WebSocketDisconnect:
        connection_manager.disconnect_plan(plan_id, websocket)
    except Exception:
        connection_manager.disconnect_plan(plan_id, websocket)


@router.websocket("/ws/contexts/{entity_id}")
async def ws_context_status(
    websocket: WebSocket,
    entity_id: str,
    tenant_id: str = Query(default=settings.DEFAULT_TENANT_ID),
):
    await connection_manager.connect_context(entity_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        connection_manager.disconnect_context(entity_id, websocket)
    except Exception:
        connection_manager.disconnect_context(entity_id, websocket)
