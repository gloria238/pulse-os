"""Workflow Projector — projects workflow.* events into workflow_runs/steps tables.

Triggered when event type matches *.workflow.* pattern.
"""

import structlog
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pulse.models.workflow_run import WorkflowRun, WorkflowStep
from pulse.models.event import Event

log = structlog.get_logger()


async def on_workflow_event(tenant_id: UUID, event: Event, db: AsyncSession) -> None:
    payload = event.payload
    event_type = event.type

    if event_type.endswith(".workflow.started"):
        run = WorkflowRun(
            tenant_id=tenant_id,
            workflow_type=payload.get("workflow_type", "unknown"),
            processor_id=event.source_type,
            external_ref_id=payload.get("external_ref_id"),
            status="running",
            based_on_event_ids=[event.id],
        )
        db.add(run)
        await db.flush()
        log.info(
            "workflow.started",
            tenant_id=str(tenant_id),
            run_id=str(run.id),
            workflow_type=run.workflow_type,
        )

    elif event_type.endswith(".workflow.step_completed"):
        run = await _get_workflow_run(
            db, tenant_id, event.source_type, payload.get("workflow_run_ref")
        )
        if run:
            step_name = payload.get("step_name", "unknown")
            step_order = payload.get("step_order", 0)
            status = payload.get("status", "pending")

            # Upsert: update if exists, insert if not
            existing = await db.execute(
                select(WorkflowStep).where(
                    WorkflowStep.workflow_run_id == run.id,
                    WorkflowStep.step_name == step_name,
                    WorkflowStep.step_order == step_order,
                )
            )
            step = existing.scalar()
            if step:
                step.status = status
                step.event_id = event.id
                if status in ("completed", "failed", "skipped"):
                    from datetime import datetime
                    step.ended_at = datetime.utcnow()
            else:
                from datetime import datetime
                step = WorkflowStep(
                    workflow_run_id=run.id,
                    step_name=step_name,
                    step_order=step_order,
                    status=status,
                    event_id=event.id,
                    ended_at=datetime.utcnow() if status in ("completed", "failed", "skipped") else None,
                )
                db.add(step)
            await db.flush()

            log.info(
                "workflow.step_completed",
                tenant_id=str(tenant_id),
                run_id=str(run.id),
                step=step_name,
                status=status,
            )

    elif event_type.endswith(".workflow.completed"):
        run = await _get_workflow_run(
            db, tenant_id, event.source_type, payload.get("workflow_run_ref")
        )
        if run:
            from datetime import datetime
            run.status = payload.get("final_status", "completed")
            run.ended_at = datetime.utcnow()
            run.outcome = payload.get("outcome", {})
            await db.flush()
            log.info(
                "workflow.completed",
                tenant_id=str(tenant_id),
                run_id=str(run.id),
                status=run.status,
            )


async def _get_workflow_run(
    db: AsyncSession, tenant_id: UUID, processor_id: str, external_ref_id: str | None
) -> WorkflowRun | None:
    if not external_ref_id:
        return None
    result = await db.execute(
        select(WorkflowRun).where(
            WorkflowRun.tenant_id == tenant_id,
            WorkflowRun.processor_id == processor_id,
            WorkflowRun.external_ref_id == external_ref_id,
        )
    )
    return result.scalar()
