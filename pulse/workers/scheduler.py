"""APScheduler — standalone scheduler service for periodic drift checks (v0.2).
Runs as a single-instance docker-compose service with Redis lock to prevent duplicate execution.
"""
import asyncio
import sys
import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from pulse.config import settings

log = structlog.get_logger()


def _get_redis():
    import redis as redis_lib
    return redis_lib.from_url(settings.REDIS_URL, decode_responses=True)


async def daily_drift_check():
    """Daily drift detection at 02:00 UTC. Redis lock ensures single execution."""
    r = _get_redis()
    acquired = r.set("drift_check_lock", "1", nx=True, ex=3600)
    if not acquired:
        log.info("drift.scheduler.skipped", reason="lock_not_acquired")
        return

    try:
        from pulse.services.drift_detector import run_all_tenant_drift_checks
        alerts = await run_all_tenant_drift_checks()
        log.info("drift.scheduler.done", total_alerts=alerts)
    except Exception as e:
        log.error("drift.scheduler.failed", error=str(e))
    finally:
        r.delete("drift_check_lock")


async def main():
    scheduler = AsyncIOScheduler()
    scheduler.add_job(daily_drift_check, "cron", hour=2, minute=0)
    scheduler.start()
    log.info("scheduler.started", jobs=["daily_drift_check @ 02:00 UTC"])

    # Keep event loop alive
    try:
        while True:
            await asyncio.sleep(60)
    except KeyboardInterrupt:
        scheduler.shutdown()


if __name__ == "__main__":
    # Allow running as `python -m pulse.workers.scheduler`
    asyncio.run(main())
