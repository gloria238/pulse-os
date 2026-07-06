"""Planning Engine service — CRUD + LangGraph 4-node reasoning chain (v0.2)."""
import asyncio
import json
import structlog
import time
from datetime import datetime, timezone
from uuid import UUID
from typing import TypedDict

from openai import AsyncOpenAI
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from langgraph.graph import StateGraph, START, END

from pulse.config import settings
from pulse.models.plan import Plan, PlanTask
from pulse.models.context import Context
from pulse.models.entity import Entity

log = structlog.get_logger()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_redis():
    import redis as redis_lib
    return redis_lib.from_url(settings.REDIS_URL, decode_responses=True)


def _get_redis_raw():
    import redis as redis_lib
    return redis_lib.from_url(settings.REDIS_URL)


def _publish_progress(plan_id: UUID, msg: dict):
    try:
        r = _get_redis_raw()
        r.publish(f"plan:{plan_id}:progress", json.dumps(msg, default=str))
    except Exception:
        log.warning("redis.publish.failed", plan_id=str(plan_id))


def _get_planning_client() -> AsyncOpenAI:
    return AsyncOpenAI(api_key=settings.DEEPSEEK_API_KEY, base_url=settings.DEEPSEEK_BASE_URL)


def _parse_json_response(content: str) -> list | dict:
    """Robust JSON extraction. Multiple fallback strategies for malformed AI output."""
    text = content.strip()

    # Remove code fences
    if text.startswith("```"):
        lines = text.split("\n")
        inner = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(inner).strip()

    # Try direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Try json.JSONDecoder — parses only the first complete JSON value
    try:
        decoder = json.JSONDecoder()
        result, _ = decoder.raw_decode(text)
        return result
    except json.JSONDecodeError:
        pass

    # Bracket matching — find first [ or {, track depth for BOTH bracket types
    for target in ["[", "{"]:
        start = text.find(target)
        if start == -1:
            continue
        depth_square = 0
        depth_curly = 0
        for i in range(start, len(text)):
            ch = text[i]
            if ch == "[":
                depth_square += 1
            elif ch == "]":
                depth_square -= 1
            elif ch == "{":
                depth_curly += 1
            elif ch == "}":
                depth_curly -= 1
            if depth_square == 0 and depth_curly == 0 and i > start:
                try:
                    return json.loads(text[start:i + 1])
                except json.JSONDecodeError:
                    break
        if depth_square == 0 and depth_curly == 0:
            break

    raise ValueError(f"JSON parse failed: {content[:300]}")


# ---------------------------------------------------------------------------
# Context helpers
# ---------------------------------------------------------------------------

async def _get_active_context(db: AsyncSession, tenant_id: UUID, entity_id: UUID) -> Context | None:
    result = await db.execute(
        select(Context).where(
            Context.tenant_id == tenant_id,
            Context.anchor_id == entity_id,
            Context.status != "archived",
        ).order_by(Context.version.desc()).limit(1)
    )
    return result.scalar()


async def _resolve_context(db: AsyncSession, tenant_id: UUID, entity_id: UUID) -> tuple[dict, str]:
    context = await _get_active_context(db, tenant_id, entity_id)
    if context is None:
        return {"summary": "", "key_entities": [], "timeline": []}, "no_context"
    if context.status == "stale":
        from rq import Queue
        Queue("pulse-default", connection=_get_redis()).enqueue(
            "pulse.workers.rq_worker.rebuild_context_job", str(tenant_id), str(entity_id), job_timeout=120)
        return {"summary": context.summary or "", "key_entities": context.key_entities or [],
                "timeline": context.timeline or []}, "stale"
    if context.summary:
        return {"summary": context.summary, "key_entities": context.key_entities or [],
                "timeline": context.timeline or []}, "full"
    return {"summary": "", "key_entities": context.key_entities or [],
            "timeline": context.timeline or []}, "attributes_only"


# ---------------------------------------------------------------------------
# LangGraph State & Graph
# ---------------------------------------------------------------------------

class PlanningState(TypedDict):
    tenant_id: str
    entity: dict
    context: dict
    context_mode: str
    goal: str
    sub_goals: list[dict]
    tasks: list[dict]
    scored_tasks: list[dict]
    plan_result: dict
    node_timings: dict


def _build_planning_graph() -> StateGraph:
    graph = StateGraph(PlanningState)
    graph.add_node("goal_decomposer", _decompose_goal)
    graph.add_node("task_generator", _generate_tasks)
    graph.add_node("prioritizer", _prioritize_tasks)
    graph.add_node("plan_assembler", _assemble_plan)
    graph.add_edge(START, "goal_decomposer")
    graph.add_edge("goal_decomposer", "task_generator")
    graph.add_edge("task_generator", "prioritizer")
    graph.add_edge("prioritizer", "plan_assembler")
    graph.add_edge("plan_assembler", END)
    return graph


# ---------------------------------------------------------------------------
# Node 1: goal_decomposer (deepseek-v4-pro)
# ---------------------------------------------------------------------------

async def _decompose_goal(state: PlanningState) -> dict:
    t0 = time.monotonic()
    mode = state["context_mode"]
    mode_hint = {
        "full": "请基于以下完整上下文进行目标分解。",
        "stale": "注意：以下上下文可能不是最新的，请基于已有信息推理。",
        "attributes_only": "上下文摘要暂缺，请基于实体基本信息直接分解目标。",
        "no_context": "该实体尚未生成上下文，请基于实体基本信息直接分解目标。",
    }.get(mode, "")

    prompt = f"""你是一个企业战略分析助手。将高层目标分解为 3-7 个具体子目标。

高层目标：{state["goal"]}
实体信息：{json.dumps(state["entity"], ensure_ascii=False)}
上下文：{json.dumps(state["context"], ensure_ascii=False)}
{mode_hint}

以 JSON 数组格式输出，每个元素含 description (str), priority_weight (float 0-1), related_entities (str[]).
不要输出任何其他内容。"""

    client = _get_planning_client()
    resp = await client.chat.completions.create(
        model=settings.PLANNING_MODEL, messages=[{"role": "user", "content": prompt}],
        temperature=0.3, max_tokens=2000)
    content = resp.choices[0].message.content.strip()
    sub_goals = _parse_json_response(content)
    if not isinstance(sub_goals, list):
        sub_goals = [sub_goals]

    elapsed = time.monotonic() - t0
    state["node_timings"]["goal_decomposer"] = elapsed
    log.info("planning.node.done", node="goal_decomposer", sub_goals=len(sub_goals), elapsed=round(elapsed, 2))
    return {"sub_goals": sub_goals}


# ---------------------------------------------------------------------------
# Node 2: task_generator (deepseek-v4-flash)
# ---------------------------------------------------------------------------

async def _generate_tasks(state: PlanningState) -> dict:
    t0 = time.monotonic()
    prompt = f"""你是一个项目执行规划助手。将子目标分解为具体可执行任务。

子目标：{json.dumps(state["sub_goals"], ensure_ascii=False)}
实体类型：{state["entity"].get("type", "unknown")}

每个子目标展开 1-3 个任务。以 JSON 数组格式输出，每个元素含:
title (str), description (str), step_order (int, from 1), sub_goal_index (int)
不要输出任何其他内容。"""

    client = _get_planning_client()
    resp = await client.chat.completions.create(
        model=settings.PLANNING_FAST_MODEL, messages=[{"role": "user", "content": prompt}],
        temperature=0.3, max_tokens=3000)
    content = resp.choices[0].message.content.strip()
    tasks = _parse_json_response(content)
    if not isinstance(tasks, list):
        tasks = [tasks]

    elapsed = time.monotonic() - t0
    state["node_timings"]["task_generator"] = elapsed
    log.info("planning.node.done", node="task_generator", tasks=len(tasks), elapsed=round(elapsed, 2))
    return {"tasks": tasks}


# ---------------------------------------------------------------------------
# Node 3: prioritizer (deepseek-v4-flash)
# ---------------------------------------------------------------------------

async def _prioritize_tasks(state: PlanningState) -> dict:
    t0 = time.monotonic()
    prompt = f"""你是一个任务优先级评估助手。为每个任务添加评分和分配建议。

任务列表：{json.dumps(state["tasks"], ensure_ascii=False)}

在 JSON 中为每个任务添加以下字段（保留原有字段）:
- priority_score (float 0-1, 越高越优先)
- confidence_score (float 0-1)
- estimated_effort (str: "2h" | "1d" | "3d" | "1w" | "2w")
- assigned_processor (str: "human" | "salesagent" | "system")

以 JSON 数组格式输出，不要输出任何其他内容。"""

    client = _get_planning_client()
    resp = await client.chat.completions.create(
        model=settings.PLANNING_FAST_MODEL, messages=[{"role": "user", "content": prompt}],
        temperature=0.2, max_tokens=3000)
    content = resp.choices[0].message.content.strip()
    scored_tasks = _parse_json_response(content)
    if not isinstance(scored_tasks, list):
        scored_tasks = [scored_tasks]

    # Normalize: ensure floats
    for t in scored_tasks:
        if "priority_score" in t:
            t["priority_score"] = float(t["priority_score"])
        if "confidence_score" in t:
            t["confidence_score"] = float(t["confidence_score"])
        if "step_order" in t:
            t["step_order"] = int(t["step_order"])

    elapsed = time.monotonic() - t0
    state["node_timings"]["prioritizer"] = elapsed
    log.info("planning.node.done", node="prioritizer", tasks=len(scored_tasks), elapsed=round(elapsed, 2))
    return {"scored_tasks": scored_tasks}


# ---------------------------------------------------------------------------
# Node 4: plan_assembler (deepseek-v4-pro)
# ---------------------------------------------------------------------------

async def _assemble_plan(state: PlanningState) -> dict:
    t0 = time.monotonic()
    prompt = f"""你是一个企业决策规划助手。基于以下信息生成最终执行计划。

目标：{state["goal"]}
子目标：{json.dumps(state["sub_goals"], ensure_ascii=False)}
评分后的任务：{json.dumps(state["scored_tasks"], ensure_ascii=False)}

输出一个 JSON 对象，包含:
- overall_confidence (float 0-1, 整体置信度)
- execution_summary (str, 1-2 句摘要)
- tasks (数组, 按 priority_score 降序排列, 保持原有字段, dependencies 字段用 step_order 编号列表标注依赖, 如 [1, 3])

只输出 JSON，不要其他内容。"""

    client = _get_planning_client()
    resp = await client.chat.completions.create(
        model=settings.PLANNING_MODEL, messages=[{"role": "user", "content": prompt}],
        temperature=0.3, max_tokens=4000)
    content = resp.choices[0].message.content.strip()
    plan_result = _parse_json_response(content)
    if isinstance(plan_result, list):
        plan_result = {"overall_confidence": 0.5, "execution_summary": "", "tasks": plan_result}

    if "overall_confidence" in plan_result:
        plan_result["overall_confidence"] = float(plan_result["overall_confidence"])

    elapsed = time.monotonic() - t0
    state["node_timings"]["plan_assembler"] = elapsed
    log.info("planning.node.done", node="plan_assembler", elapsed=round(elapsed, 2))
    return {"plan_result": plan_result}


# ---------------------------------------------------------------------------
# Graph execution & persistence
# ---------------------------------------------------------------------------

async def _run_planning_graph(tenant_id_str: str, plan_id_str: str) -> None:
    """Run full 4-node LangGraph pipeline. Called from RQ Worker via asyncio.run."""
    tenant_id = UUID(tenant_id_str)
    plan_id = UUID(plan_id_str)

    from pulse.db import async_session
    async with async_session() as db:
        result = await db.execute(select(Plan).where(Plan.id == plan_id))
        plan = result.scalar()
        if not plan:
            log.error("planning.plan_not_found", plan_id=plan_id_str)
            return
        plan.status = "generating"
        await db.commit()

        entity_result = await db.execute(select(Entity).where(Entity.id == plan.anchor_entity_id))
        entity = entity_result.scalar()
        entity_dict = {"id": str(entity.id), "name": entity.name, "type": entity.type,
                       "attributes": entity.attributes or {}} if entity else {
            "id": str(plan.anchor_entity_id), "name": "unknown", "type": "unknown", "attributes": {}}

        context_data, context_mode = await _resolve_context(db, tenant_id, plan.anchor_entity_id)

    try:
        graph = _build_planning_graph().compile()
        initial_state: PlanningState = {
            "tenant_id": str(tenant_id), "entity": entity_dict, "context": context_data,
            "context_mode": context_mode, "goal": plan.goal, "sub_goals": [],
            "tasks": [], "scored_tasks": [], "plan_result": {}, "node_timings": {},
        }
        _publish_progress(plan_id, {"node": "start", "progress": 0.0, "status": "started"})

        final_state = await asyncio.wait_for(graph.ainvoke(initial_state), timeout=120)

        await _write_plan_result(plan_id_str, tenant_id, final_state)
    except asyncio.TimeoutError:
        log.error("planning.timeout", plan_id=plan_id_str)
        await _mark_plan_abandoned(plan_id_str, "timeout after 120s")
    except Exception as e:
        log.error("planning.failed", plan_id=plan_id_str, error=str(e))
        await _mark_plan_abandoned(plan_id_str, str(e)[:500])


async def _write_plan_result(plan_id_str: str, tenant_id: UUID, state: PlanningState):
    from pulse.db import async_session
    async with async_session() as db:
        result = await db.execute(select(Plan).where(Plan.id == UUID(plan_id_str)))
        plan = result.scalar()
        if not plan:
            return

        plan_result = state.get("plan_result", {})
        overall_conf = float(plan_result.get("overall_confidence", 0.5))
        final_tasks = plan_result.get("tasks", state.get("scored_tasks", [])) or state.get("scored_tasks", [])

        plan.sub_goals = state.get("sub_goals", [])
        plan.overall_confidence = overall_conf
        plan.status = "draft"
        await db.flush()

        # Clear previous tasks and insert generated ones
        existing = (await db.execute(select(PlanTask).where(PlanTask.plan_id == plan.id))).scalars().all()
        for t in existing:
            await db.delete(t)
        await db.flush()

        for i, t in enumerate(final_tasks):
            deps = t.get("dependencies", [])
            if isinstance(deps, str):
                deps = [deps]
            # Filter: only keep valid UUIDs (model might return task titles)
            clean_deps = []
            for d in deps:
                try:
                    UUID(str(d))
                    clean_deps.append(str(d))
                except (ValueError, AttributeError):
                    pass  # skip non-UUID dependency references
            task = PlanTask(
                plan_id=plan.id, tenant_id=tenant_id,
                title=t.get("title", f"Task {i + 1}"),
                description=t.get("description"),
                priority_score=float(t.get("priority_score", 0.5)),
                confidence_score=float(t.get("confidence_score", 0.5)),
                step_order=int(t.get("step_order", i + 1)),
                dependencies=[UUID(d) for d in clean_deps],
                assigned_processor=str(t["assigned_processor"]) if t.get("assigned_processor") else None,
                estimated_effort=str(t["estimated_effort"]) if t.get("estimated_effort") else None,
                status="pending",
            )
            db.add(task)
        await db.commit()

        log.info("planning.complete", plan_id=plan_id_str, tasks=len(final_tasks),
                 confidence=overall_conf, timings=state.get("node_timings", {}))

        _publish_progress(UUID(plan_id_str), {
            "node": "plan_assembler", "status": "ready", "progress": 1.0,
            "plan_status": "draft", "task_count": len(final_tasks),
            "overall_confidence": overall_conf,
        })


async def _mark_plan_abandoned(plan_id_str: str, reason: str):
    try:
        from pulse.db import async_session
        async with async_session() as db:
            result = await db.execute(select(Plan).where(Plan.id == UUID(plan_id_str)))
            plan = result.scalar()
            if plan:
                plan.status = "abandoned"
                await db.commit()
                log.info("planning.abandoned", plan_id=plan_id_str, reason=reason)
    except Exception as e:
        log.error("planning.mark_abandoned_failed", plan_id=plan_id_str, error=str(e))


# ---------------------------------------------------------------------------
# CRUD helpers (M4 compat + M6 closed loop)
# ---------------------------------------------------------------------------

async def create_plan_skeleton(db: AsyncSession, tenant_id: UUID, entity_id: UUID, goal: str) -> tuple[UUID, str]:
    context_data, mode = await _resolve_context(db, tenant_id, entity_id)
    plan = Plan(tenant_id=tenant_id, anchor_entity_id=entity_id, goal=goal,
                context_id=None, context_version=None, status="generating",
                sub_goals=[], overall_confidence=None)
    db.add(plan)
    await db.flush()
    log.info("plan.created", tenant_id=str(tenant_id), plan_id=str(plan.id), mode=mode)
    return plan.id, mode


async def get_plan(db: AsyncSession, tenant_id: UUID, plan_id: UUID) -> dict:
    result = await db.execute(select(Plan).where(Plan.id == plan_id, Plan.tenant_id == tenant_id))
    plan = result.scalar()
    if not plan:
        return None
    tasks_result = await db.execute(
        select(PlanTask).where(PlanTask.plan_id == plan.id).order_by(PlanTask.step_order))
    tasks = tasks_result.scalars().all()
    d = _plan_to_dict(plan, tasks)
    if plan.status == "generating":
        d["estimated_seconds"] = 45
    return d


async def list_plans(db: AsyncSession, tenant_id: UUID, entity_id: UUID | None = None, status: str | None = None) -> list[dict]:
    q = select(Plan).where(Plan.tenant_id == tenant_id)
    if entity_id:
        q = q.where(Plan.anchor_entity_id == entity_id)
    if status:
        q = q.where(Plan.status == status)
    q = q.order_by(Plan.generated_at.desc()).limit(200)
    plans = (await db.execute(q)).scalars().all()
    summaries = []
    for p in plans:
        total = (await db.execute(select(func.count(PlanTask.id)).where(PlanTask.plan_id == p.id))).scalar()
        done = (await db.execute(
            select(func.count(PlanTask.id)).where(PlanTask.plan_id == p.id, PlanTask.status == "done"))).scalar()
        summaries.append({"id": str(p.id), "anchor_entity_id": str(p.anchor_entity_id),
                          "goal": p.goal, "status": p.status,
                          "generated_at": p.generated_at.isoformat(), "task_count": total, "tasks_done": done})
    return summaries


async def update_task_status(
    db: AsyncSession, tenant_id: UUID, task_id: UUID, new_status: str, result_note: str | None = None
) -> dict:
    result = await db.execute(select(PlanTask).where(PlanTask.id == task_id, PlanTask.tenant_id == tenant_id))
    task = result.scalar()
    if not task:
        return None
    now = datetime.now(timezone.utc)
    if new_status == "in_progress" and task.status == "pending":
        task.started_at = now
    elif new_status in ("done", "skipped", "failed"):
        task.completed_at = now
    task.status = new_status
    await db.flush()
    log.info("task.status_updated", task_id=str(task_id), new_status=new_status)
    if new_status in ("done", "skipped", "failed"):
        plan = (await db.execute(select(Plan).where(Plan.id == task.plan_id))).scalar()
        pending = (await db.execute(
            select(func.count(PlanTask.id)).where(
                PlanTask.plan_id == plan.id, PlanTask.status.in_(["pending", "in_progress"])))).scalar()
        if pending == 0:
            plan.status = "completed"
            plan.completed_at = now
            log.info("plan.completed", plan_id=str(plan.id))
    return _task_to_dict(task)


def _plan_to_dict(plan: Plan, tasks: list[PlanTask]) -> dict:
    return {
        "id": str(plan.id), "tenant_id": str(plan.tenant_id),
        "anchor_entity_id": str(plan.anchor_entity_id),
        "context_id": str(plan.context_id) if plan.context_id else None,
        "context_version": plan.context_version, "goal": plan.goal,
        "sub_goals": plan.sub_goals or [], "status": plan.status,
        "overall_confidence": float(plan.overall_confidence) if plan.overall_confidence else None,
        "generated_at": plan.generated_at.isoformat(),
        "activated_at": plan.activated_at.isoformat() if plan.activated_at else None,
        "completed_at": plan.completed_at.isoformat() if plan.completed_at else None,
        "tasks": [_task_to_dict(t) for t in tasks],
        "estimated_seconds": 45 if plan.status == "generating" else None,
    }


def _task_to_dict(task: PlanTask) -> dict:
    return {
        "id": str(task.id), "plan_id": str(task.plan_id), "title": task.title,
        "description": task.description,
        "priority_score": float(task.priority_score), "confidence_score": float(task.confidence_score),
        "step_order": task.step_order,
        "dependencies": [str(d) for d in (task.dependencies or [])],
        "assigned_processor": task.assigned_processor, "estimated_effort": task.estimated_effort,
        "status": task.status,
        "started_at": task.started_at.isoformat() if task.started_at else None,
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
    }
