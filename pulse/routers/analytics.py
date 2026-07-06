"""Analytics Router — Evolution Loop drift + model comparison + outcome summary (v0.2)."""
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, and_, case
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.config import settings
from pulse.db import async_session
from pulse.models.assessor_drift_log import AssessorDriftLog
from pulse.models.decision_outcome import DecisionOutcome

router = APIRouter(tags=["analytics"])


async def get_db() -> AsyncSession:
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


@router.get("/analytics/drift-log")
async def get_drift_log(
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    assessor_version: str | None = Query(None),
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
):
    q = select(AssessorDriftLog).where(AssessorDriftLog.tenant_id == tenant_id)
    if assessor_version:
        q = q.where(AssessorDriftLog.assessor_version == assessor_version)
    q = q.order_by(AssessorDriftLog.period_start.desc()).limit(days * 10)
    result = await db.execute(q)
    rows = result.scalars().all()

    return [{
        "id": str(r.id),
        "assessor_version": r.assessor_version,
        "decision_type": r.decision_type,
        "period_start": r.period_start.isoformat(),
        "period_end": r.period_end.isoformat(),
        "total_signals": r.total_signals,
        "human_override_count": r.human_override_count,
        "drift_rate": float(r.drift_rate),
        "alert_threshold": float(r.alert_threshold),
        "is_alert": r.is_alert,
        "computed_at": r.computed_at.isoformat(),
    } for r in rows]


@router.get("/analytics/model-comparison")
async def get_model_comparison(
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    decision_type: str = Query(...),
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
):
    from datetime import datetime, timedelta, timezone
    since = datetime.now(timezone.utc) - timedelta(days=days)

    result = await db.execute(
        select(
            DecisionOutcome.assessor_version,
            func.count().label("total"),
            func.sum(case((DecisionOutcome.outcome_signal == "positive", 1), else_=0)).label("positive_count"),
            func.avg(DecisionOutcome.metric_value).label("avg_metric"),
        ).where(
            DecisionOutcome.tenant_id == tenant_id,
            DecisionOutcome.decision_type == decision_type,
            DecisionOutcome.signaled_at >= since,
            DecisionOutcome.assessor_version.isnot(None),
        ).group_by(DecisionOutcome.assessor_version)
    )

    return [{
        "assessor_version": row[0],
        "total": row[1],
        "positive_count": int(row[2] or 0),
        "positive_rate": round(float(row[2] or 0) / max(float(row[1]), 1), 4),
        "avg_metric_value": round(float(row[3]), 4) if row[3] else None,
    } for row in result]


@router.get("/analytics/outcome-summary")
async def get_outcome_summary(
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    period: str = Query("7d", pattern="^(7d|30d|90d)$"),
    db: AsyncSession = Depends(get_db),
):
    from datetime import datetime, timedelta, timezone
    days_map = {"7d": 7, "30d": 30, "90d": 90}
    since = datetime.now(timezone.utc) - timedelta(days=days_map[period])

    # Total signals
    total_result = await db.execute(
        select(func.count()).where(
            DecisionOutcome.tenant_id == tenant_id,
            DecisionOutcome.signaled_at >= since,
        )
    )
    total = total_result.scalar()

    positive_result = await db.execute(
        select(func.count()).where(
            DecisionOutcome.tenant_id == tenant_id,
            DecisionOutcome.signaled_at >= since,
            DecisionOutcome.outcome_signal == "positive",
        )
    )
    positive = positive_result.scalar()

    # Top decision types
    top_types = await db.execute(
        select(
            DecisionOutcome.decision_type,
            func.count().label("cnt"),
        ).where(
            DecisionOutcome.tenant_id == tenant_id,
            DecisionOutcome.signaled_at >= since,
        ).group_by(DecisionOutcome.decision_type).order_by(func.count().desc()).limit(10)
    )

    # Null context tracking
    null_ctx = await db.execute(
        select(func.count()).where(
            DecisionOutcome.tenant_id == tenant_id,
            DecisionOutcome.signaled_at >= since,
            DecisionOutcome.context_id.is_(None),
        )
    )

    # Active drift alerts
    alerts = await db.execute(
        select(func.count()).where(
            AssessorDriftLog.tenant_id == tenant_id,
            AssessorDriftLog.is_alert == True,
        )
    )

    return {
        "period": period,
        "total_signals": total,
        "positive_count": positive,
        "positive_rate": round(float(positive) / max(float(total), 1), 4) if total else 0,
        "top_decision_types": [
            {"decision_type": row[0], "count": row[1]} for row in top_types
        ],
        "null_context_count": null_ctx.scalar() or 0,
        "active_drift_alerts": alerts.scalar() or 0,
    }
