"""Drift Detector — Loop 2: periodic assessor drift detection (v0.2)."""
import structlog
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from pulse.models.decision_outcome import DecisionOutcome
from pulse.models.assessor_drift_log import AssessorDriftLog
from pulse.config import settings

log = structlog.get_logger()


async def run_drift_check_for_tenant(db: AsyncSession, tenant_id: UUID) -> int:
    """Calculate drift rates for all assessor+decision_type pairs. Returns number of alerts."""
    end_date = datetime.now(timezone.utc)
    start_date = end_date - timedelta(days=7)
    threshold = settings.DRIFT_ALERT_THRESHOLD
    alerts = 0

    # Group by (assessor_version, decision_type)
    groups = await db.execute(
        select(
            DecisionOutcome.assessor_version,
            DecisionOutcome.decision_type,
            func.count().label("total"),
            func.sum(
                func.case(
                    (and_(
                        DecisionOutcome.outcome_signal == "negative",
                        DecisionOutcome.signal_source == "human",
                    ), 1),
                    else_=0,
                )
            ).label("overrides"),
        ).where(
            DecisionOutcome.tenant_id == tenant_id,
            DecisionOutcome.signaled_at >= start_date,
            DecisionOutcome.signaled_at < end_date,
            DecisionOutcome.assessor_version.isnot(None),
        ).group_by(
            DecisionOutcome.assessor_version,
            DecisionOutcome.decision_type,
        )
    )

    for row in groups:
        assessor_version, decision_type, total, overrides = row
        if total == 0:
            continue
        drift_rate = float(overrides) / float(total)
        is_alert = drift_rate > threshold

        db.add(AssessorDriftLog(
            tenant_id=tenant_id,
            assessor_version=assessor_version,
            decision_type=decision_type,
            period_start=start_date,
            period_end=end_date,
            total_signals=total,
            human_override_count=int(overrides),
            drift_rate=drift_rate,
            alert_threshold=threshold,
            is_alert=is_alert,
        ))
        if is_alert:
            alerts += 1
            log.warning("drift.alert", tenant_id=str(tenant_id), assessor=assessor_version,
                        decision_type=decision_type, drift_rate=round(drift_rate, 4))

    await db.commit()
    log.info("drift.check_done", tenant_id=str(tenant_id), groups=len(groups.all()), alerts=alerts)
    return alerts


async def run_all_tenant_drift_checks() -> int:
    """Run drift check for all tenants. Called by scheduler."""
    from pulse.db import async_session
    from pulse.models.entity import Entity  # get distinct tenants

    total_alerts = 0
    async with async_session() as db:
        result = await db.execute(select(Entity.tenant_id).distinct())
        tenants = [row[0] for row in result]

        for tenant_id in tenants:
            try:
                alerts = await run_drift_check_for_tenant(db, tenant_id)
                total_alerts += alerts
            except Exception as e:
                log.error("drift.check_failed", tenant_id=str(tenant_id), error=str(e))

    return total_alerts
