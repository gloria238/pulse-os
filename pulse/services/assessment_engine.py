"""Assessment Engine — runs system rules and AI scoring per ingested event.

Triggered async by RQ worker after event ingestion.
"""

import json
import structlog
from uuid import UUID

from openai import AsyncOpenAI

from pulse.config import settings
from pulse.models.assessment import Assessment

log = structlog.get_logger()

# Source reliability preset scores (0–1)
SOURCE_RELIABILITY_MAP = {
    "github": 0.95,
    "news_rss": 0.70,
    "manual_input": 0.85,
    "webhook": 0.80,
    "salesagent": 0.90,
    "internal": 0.95,
}

AI_RELEVANCE_PROMPT = """你是一个企业信息分析助手。评估以下事件对业务的关联程度。

事件类型: {event_type}
事件来源: {source_type}
事件内容: {payload_json}

请以 JSON 格式输出:
{{"score": 0.0-1.0, "reason": "一句话说明为什么给这个分数"}}

业务关联度评判标准:
- 1.0: 直接影响核心业务（客户状态变更、合同签署、关键决策）
- 0.7-0.9: 明显影响业务运营（PR合并、重要新闻发布）
- 0.4-0.6: 可能有间接影响（一般性更新、日常记录）
- 0.1-0.3: 几乎与业务无关（技术细节、边缘信息）
- 0.0: 完全无关"""


def _get_ai_client() -> AsyncOpenAI:
    return AsyncOpenAI(api_key=settings.DEEPSEEK_API_KEY, base_url=settings.DEEPSEEK_BASE_URL)


async def run_assessments(tenant_id: UUID, event_id: UUID, event_type: str, source_type: str, payload: dict) -> list[Assessment]:
    """Run all assessments for one event. Returns Assessment records to batch-insert."""
    assessments = []

    # 1. System assessment: source reliability
    source_score = SOURCE_RELIABILITY_MAP.get(source_type, 0.5)
    assessments.append(
        Assessment(
            tenant_id=tenant_id,
            event_id=event_id,
            assessor_type="system",
            assessor_id="source_reliability_v1",
            assessor_version="1.0.0",
            assessment_type="source_reliability",
            score=source_score,
        )
    )

    # 2. AI assessment: business relevance
    try:
        relevance_score, reason = await _ai_score_relevance(event_type, source_type, payload)
        model = settings.AI_MODEL
        assessments.append(
            Assessment(
                tenant_id=tenant_id,
                event_id=event_id,
                assessor_type="ai",
                assessor_id=model,
                assessor_version=model,
                assessment_type="business_relevance",
                score=relevance_score,
                reason=reason,
            )
        )
    except Exception as e:
        log.warning("ai.assessment.failed", event_id=str(event_id), error=str(e))
        # Fallback: neutral AI score on failure
        assessments.append(
            Assessment(
                tenant_id=tenant_id,
                event_id=event_id,
                assessor_type="ai",
                assessor_id=settings.AI_MODEL,
                assessor_version=settings.AI_MODEL,
                assessment_type="business_relevance",
                score=0.5,
                reason=f"AI scoring failed: {str(e)[:200]}",
            )
        )

    return assessments


async def _ai_score_relevance(event_type: str, source_type: str, payload: dict) -> tuple[float, str]:
    client = _get_ai_client()
    payload_json = json.dumps(payload, ensure_ascii=False, default=str)
    prompt = AI_RELEVANCE_PROMPT.format(
        event_type=event_type,
        source_type=source_type,
        payload_json=payload_json[:2000],
    )

    resp = await client.chat.completions.create(
        model=settings.AI_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
        max_tokens=200,
    )

    content = resp.choices[0].message.content.strip().strip()
    # Strip markdown code fences if present
    if content.startswith("```"):
        lines = content.split("\n")
        content = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
    result = json.loads(content)
    return float(result["score"]), result.get("reason", "")


async def batch_write_assessments(db_session, assessments: list[Assessment]) -> None:
    """Batch-insert assessments in a single query."""
    if not assessments:
        return
    db_session.add_all(assessments)
    await db_session.flush()
