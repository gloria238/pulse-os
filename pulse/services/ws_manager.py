"""WebSocket ConnectionManager with Redis Pub/Sub relay (v0.2)."""
import asyncio
import json
import structlog
from fastapi import WebSocket

from pulse.config import settings

log = structlog.get_logger()


class ConnectionManager:
    """Manages WebSocket connections per entity_id / plan_id. Relays Redis Pub/Sub to clients."""

    def __init__(self):
        self._plan_connections: dict[str, list[WebSocket]] = {}
        self._context_connections: dict[str, list[WebSocket]] = {}

    async def connect_plan(self, plan_id: str, websocket: WebSocket):
        await websocket.accept()
        if plan_id not in self._plan_connections:
            self._plan_connections[plan_id] = []
        self._plan_connections[plan_id].append(websocket)
        log.info("ws.connected", type="plan", id=plan_id)

    def disconnect_plan(self, plan_id: str, websocket: WebSocket):
        if plan_id in self._plan_connections:
            self._plan_connections[plan_id].remove(websocket)
            if not self._plan_connections[plan_id]:
                del self._plan_connections[plan_id]
        log.info("ws.disconnected", type="plan", id=plan_id)

    async def connect_context(self, entity_id: str, websocket: WebSocket):
        await websocket.accept()
        if entity_id not in self._context_connections:
            self._context_connections[entity_id] = []
        self._context_connections[entity_id].append(websocket)
        log.info("ws.connected", type="context", id=entity_id)

    def disconnect_context(self, entity_id: str, websocket: WebSocket):
        if entity_id in self._context_connections:
            self._context_connections[entity_id].remove(websocket)
            if not self._context_connections[entity_id]:
                del self._context_connections[entity_id]
        log.info("ws.disconnected", type="context", id=entity_id)

    async def _broadcast(self, conns: dict[str, list[WebSocket]], key: str, message: dict):
        if key not in conns:
            return
        dead = []
        for ws in conns[key]:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            conns[key].remove(ws)
        if key in conns and not conns[key]:
            del conns[key]

    async def subscribe_redis(self):
        """Subscribe Redis Pub/Sub channels and relay to WebSocket clients.
        IMPORTANT: use psubscribe (pattern subscribe), not subscribe.
        """
        import redis.asyncio as aioredis
        r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        pubsub = r.pubsub()
        await pubsub.psubscribe("plan:*:progress", "context:*:status")
        log.info("ws.redis_subscribed", channels=["plan:*:progress", "context:*:status"])

        async for msg in pubsub.listen():
            if msg["type"] != "pmessage":
                continue
            channel = msg["channel"]  # e.g., "plan:uuid:progress" or "context:uuid:status"
            data_str = msg["data"]
            try:
                data = json.loads(data_str)
            except json.JSONDecodeError:
                continue

            parts = channel.split(":")
            if len(parts) < 3:
                continue

            if parts[0] == "plan":
                plan_id = parts[1]
                await self._broadcast(self._plan_connections, plan_id, data)
            elif parts[0] == "context":
                entity_id = parts[1]
                await self._broadcast(self._context_connections, entity_id, data)


# Singleton
connection_manager = ConnectionManager()
