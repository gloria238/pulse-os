"""Outcomes Router — POST to record decision outcomes, GET to list them."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pulse.db import async_session
from pulse.models.decision_outcome import DecisionOutcome
from pulse.models.context import Context
from pulse.config import settings
from pulse.schemas.outcome import OutcomeCreate, OutcomeResponse

router = APIRouter(tags=["outcomes"])


async def get_db() -> AsyncSession:
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


@router.post("/outcomes", response_model=OutcomeResponse)
async def create_outcome(body: OutcomeCreate, db: AsyncSession = Depends(get_db)):
    tid = body.tenant_id or UUID(settings.DEFAULT_TENANT_ID)

    # Get context version if not explicitly provided
    context_version = body.context_version
    if not context_version:
        ctx_result = await db.execute(
            select(Context.version).where(Context.id == body.context_id)
        )
        ctx_ver = ctx_result.scalar()
        context_version = ctx_ver or 1

    outcome = DecisionOutcome(
        tenant_id=tid,
        context_id=body.context_id,
        context_version=context_version,
        decision_type=body.decision_type,
        outcome_signal=body.outcome_signal,
        outcome_detail=body.outcome_detail,
        signal_source=body.signal_source,
    )
    db.add(outcome)
    await db.commit()
    await db.refresh(outcome)

    return OutcomeResponse(
        id=outcome.id,
        tenant_id=outcome.tenant_id,
        context_id=outcome.context_id,
        context_version=outcome.context_version,
        assessor_version=outcome.assessor_version,
        decision_type=outcome.decision_type,
        outcome_signal=outcome.outcome_signal,
        outcome_detail=outcome.outcome_detail,
        signaled_at=outcome.signaled_at,
        signal_source=outcome.signal_source,
    )


@router.get("/outcomes")
async def list_outcomes(
    context_id: UUID = Query(None),
    decision_type: str = Query(None),
    tenant_id: UUID = Query(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID)),
    db: AsyncSession = Depends(get_db),
):
    q = select(DecisionOutcome).where(DecisionOutcome.tenant_id == tenant_id)
    if context_id:
        q = q.where(DecisionOutcome.context_id == context_id)
    if decision_type:
        q = q.where(DecisionOutcome.decision_type == decision_type)
    q = q.order_by(DecisionOutcome.signaled_at.desc()).limit(100)

    result = await db.execute(q)
    outcomes = result.scalars().all()
    return [
        {
            "id": str(o.id),
            "tenant_id": str(o.tenant_id),
            "context_id": str(o.context_id),
            "context_version": o.context_version,
            "assessor_version": o.assessor_version,
            "decision_type": o.decision_type,
            "outcome_signal": o.outcome_signal,
            "outcome_detail": o.outcome_detail,
            "signaled_at": o.signaled_at.isoformat(),
            "signal_source": o.signal_source,
        }
        for o in outcomes
    ]
