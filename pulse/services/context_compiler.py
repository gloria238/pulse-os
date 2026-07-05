"""Context Compiler — rebuilds entity/topic context summaries with AI.

Holds a Redis lock (SET NX EX) to prevent concurrent rebuilds for the same entity.
"""

import json
import structlog
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update, and_
from sqlalchemy.ext.asyncio import AsyncSession
from openai import AsyncOpenAI

from pulse.config import settings
from pulse.models.context import Context
from pulse.models.event import Event
from pulse.models.assessment import Assessment
from pulse.models.entity import Entity

log = structlog.get_logger()

REBUILD_LOCK_TTL = 90

SUMMARY_PROMPT = """你是一个企业信息分析助手。根据以下关于实体 {entity_name} 的事件列表，
生成一份简洁的上下文摘要，用于辅助业务决策。

要求：
- summary：3-5 句话，说明当前状态和关键趋势
- timeline：最多 10 个时间节点，格式 [{{date, event_type, description}}]
- key_entities：与此实体关联最密切的其他实体列表，最多 5 个

事件列表（按时间倒序）：
{events_json}

评估信息：
{assessments_json}

以 JSON 格式输出，不要包含其他内容。"""


def _get_ai_client() -> AsyncOpenAI:
    return AsyncOpenAI(api_key=settings.DEEPSEEK_API_KEY, base_url=settings.DEEPSEEK_BASE_URL)


def _get_redis():
    import redis as redis_lib
    r = redis_lib.from_url(settings.REDIS_URL, decode_responses=True)
    return r


def try_acquire_lock(tenant_id: UUID, entity_id: UUID) -> bool:
    """Returns True if lock was acquired. Synchronous — called from RQ worker thread."""
    lock_key = f"rebuild_lock:{tenant_id}:{entity_id}"
    r = _get_redis()
    acquired = r.set(lock_key, "1", nx=True, ex=REBUILD_LOCK_TTL)
    return bool(acquired)


def release_lock(tenant_id: UUID, entity_id: UUID) -> None:
    lock_key = f"rebuild_lock:{tenant_id}:{entity_id}"
    r = _get_redis()
    r.delete(lock_key)


async def rebuild_context(tenant_id: UUID, entity_id: UUID, db: AsyncSession) -> Context | None:
    """Full context rebuild for an entity. Returns the new Context or None if skipped."""

    # 1. Mark current context as rebuilding
    await db.execute(
        update(Context)
        .where(
            and_(
                Context.tenant_id == tenant_id,
                Context.anchor_type == "entity",
                Context.anchor_id == entity_id,
                Context.status.in_(["fresh", "stale"]),
            )
        )
        .values(status="rebuilding")
    )

    # 2. Fetch entity name
    entity = await db.get(Entity, entity_id)
    entity_name = entity.name if entity else "Unknown"

    # 3. Fetch events linked to this entity (last 90 days, max 100)
    cutoff = datetime.utcnow() - timedelta(days=90)
    result = await db.execute(
        select(Event)
        .where(
            and_(
                Event.tenant_id == tenant_id,
                Event.entities.contains([{"id": str(entity_id)}]),
                Event.occurred_at >= cutoff,
            )
        )
        .order_by(Event.occurred_at.desc())
        .limit(100)
    )
    events = result.scalars().all()

    # 4. Fetch best assessments for each event (priority: human > rule > ai > system)
    event_ids = [e.id for e in events]
    assessments_map: dict[UUID, dict] = {}
    if event_ids:
        result = await db.execute(
            select(Assessment)
            .where(
                and_(
                    Assessment.tenant_id == tenant_id,
                    Assessment.event_id.in_(event_ids),
                )
            )
            .order_by(
                # priority order: human=1, rule=2, ai=3, system=4
                Assessment.assessed_at.desc(),
            )
        )
        all_assessments = result.scalars().all()
        # Take best assessment per event per type
        priority = {"human": 0, "rule": 1, "ai": 2, "system": 3}
        for a in all_assessments:
            key = (a.event_id, a.assessment_type)
            if key not in assessments_map:
                assessments_map[key] = {"score": a.score, "reason": a.reason}
            else:
                if priority.get(a.assessor_type, 99) < priority.get(
                    assessments_map[key].get("assessor_type", ""), 99
                ):
                    assessments_map[key] = {"score": a.score, "reason": a.reason}

    # 5. Filter low-quality events (business_relevance < 0.3)
    relevant_events = []
    for e in events:
        rel = assessments_map.get((e.id, "business_relevance"), {}).get("score", 1.0)
        if float(rel) >= 0.3:
            relevant_events.append(e)

    # 6. Call AI for summary
    events_json = json.dumps(
        [
            {
                "type": e.type,
                "occurred_at": e.occurred_at.isoformat() if e.occurred_at else None,
                "domain": e.domain,
                "payload": e.payload,
            }
            for e in relevant_events
        ],
        ensure_ascii=False,
        default=str,
    )
    assessments_json = json.dumps(
        {str(k[0]): v for k, v in assessments_map.items()},
        ensure_ascii=False,
        default=str,
    )

    summary = None
    timeline = []
    key_entities = []
    try:
        client = _get_ai_client()
        prompt = SUMMARY_PROMPT.format(
            entity_name=entity_name,
            events_json=events_json[:8000],
            assessments_json=assessments_json[:2000],
        )
        resp = await client.chat.completions.create(
            model=settings.AI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=1000,
        )
        content = resp.choices[0].message.content.strip().strip()
        if content.startswith("```"):
            lines = content.split("\n")
            content = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
        ai_result = json.loads(content)
        summary = ai_result.get("summary", "")
        timeline = ai_result.get("timeline", [])
        key_entities = ai_result.get("key_entities", [])
    except Exception as e:
        log.error("context.ai_summary.failed", entity_id=str(entity_id), error=str(e))
        summary = f"Context rebuild failed: {str(e)[:500]}"
        timeline = [{"date": datetime.utcnow().isoformat(), "event_type": "error", "description": str(e)[:200]}]

    # 7. Archive old active context
    old_result = await db.execute(
        select(Context)
        .where(
            and_(
                Context.tenant_id == tenant_id,
                Context.anchor_type == "entity",
                Context.anchor_id == entity_id,
                Context.status != "archived",
            )
        )
    )
    old_context = old_result.scalar()
    new_version = (old_context.version + 1) if old_context else 1

    if old_context:
        await db.execute(
            update(Context)
            .where(Context.id == old_context.id)
            .values(status="archived")
        )

    # 8. Create new context
    new_context = Context(
        tenant_id=tenant_id,
        anchor_type="entity",
        anchor_id=entity_id,
        status="fresh",
        summary=summary,
        timeline=timeline,
        key_entities=key_entities,
        based_on_event_ids=[e.id for e in relevant_events],
        based_on_assessment_ids=list(
            {a.event_id for a in all_assessments if a}
        ) if event_ids else [],
        version=new_version,
    )
    db.add(new_context)
    await db.flush()

    log.info(
        "context.rebuilt",
        tenant_id=str(tenant_id),
        entity_id=str(entity_id),
        context_id=str(new_context.id),
        event_count=len(relevant_events),
        version=new_version,
    )
    return new_context
