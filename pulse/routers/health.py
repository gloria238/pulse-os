"""Health check endpoint."""

from fastapi import APIRouter

from sqlalchemy import text
from pulse.db import async_session

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
    db_ok = False
    redis_ok = False

    try:
        async with async_session() as session:
            await session.execute(text("SELECT 1"))
            db_ok = True
    except Exception:
        db_ok = False

    try:
        import redis as redis_lib
        from pulse.config import settings
        r = redis_lib.from_url(settings.REDIS_URL, decode_responses=True)
        r.ping()
        redis_ok = True
    except Exception:
        redis_ok = False

    status = "ok" if (db_ok and redis_ok) else "degraded"
    return {"status": status, "db": "ok" if db_ok else "error", "redis": "ok" if redis_ok else "error"}
