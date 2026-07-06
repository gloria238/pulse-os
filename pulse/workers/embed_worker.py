"""Embed Worker — RQ job handler for event embedding (v0.2 M3)."""
import asyncio
import structlog

log = structlog.get_logger()


def embed_event_job(tenant_id: str, event_id: str, text: str) -> None:
    """RQ entrypoint — sync wrapper that runs async embedding pipeline."""
    from pulse.services.embed_service import embed_event
    try:
        asyncio.run(embed_event(tenant_id, event_id, text))
    except Exception as e:
        log.error("embed.job.failed", event_id=event_id, error=str(e))
        raise
