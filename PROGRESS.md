# Pulse OS — Progress

## 总体进度

| 阶段 | 状态 | 完成日期 |
|------|------|---------|
| Phase 1: v0.1 环境与基础设施 | ✅ 完成 | 2026-07-06 |
| Phase 2: v0.1 数据库 Schema | ✅ 完成 | 2026-07-06 |
| Phase 3: v0.1 后端核心 (FastAPI) | ✅ 完成 | 2026-07-06 |
| Phase 4: v0.1 前端 (Next.js 14) | ✅ 完成 | 2026-07-06 |
| **v0.2** | | |
| M0: API 模型验证 | ✅ 完成 | 2026-07-06 |
| M1: 数据地基 | ✅ 完成 | 2026-07-06 |
| M4: Planning 数据层 | ✅ 完成 | 2026-07-06 |
| M5: Planning LangGraph | ✅ 完成 | 2026-07-06 |
| M6: 执行闭环 | ✅ 完成 | 2026-07-06 |
| M2: Evolution Loop | ✅ 完成 | 2026-07-06 |
| M3: Semantic Pipeline | ✅ 完成 | 2026-07-06 |
| M7: 前端框架 (shadcn/ui) | ✅ 完成 | 2026-07-06 |
| v0.3 | 📋 规划中 | — |

---

## Phase 1-4: v0.1 + v0.1.1 ✅

- [x] 4 服务 docker-compose（postgres, redis, api, worker）
- [x] 3 个 Alembic 迁移：7+3 张核心表 + 12 seed event_schemas
- [x] 6 个 Routers：health, ingest, entities, contexts, outcomes, workflows
- [x] 5 个 Services：normalizer, assessment_engine, context_compiler, entity_index, workflow_projector
- [x] RQ Worker：process_event_async + rebuild_context_job
- [x] Next.js 14 前端：Entity 列表 / 详情 + Context 轮询 + Outcome 按钮 + Workflow 列表
- [x] 核心链路 E2E 验证通过（ingest → dedup → context → fresh）

## v0.2 Milestones ✅

### M0: API 模型验证

- [x] `deepseek-v4-pro` 聊天可用 ✅
- [x] `deepseek-v4-flash` 聊天可用 ✅
- [x] Embedding: SiliconFlow `Qwen/Qwen3-Embedding-4B` dim=1024 ✅

### M1: 数据地基

- [x] Migration 004 — `decision_outcomes` metric 列 + `assessor_drift_log` 表
- [x] Migration 005 — `plans` + `plan_tasks` 表（含 partial unique index）
- [x] Migration 006 — `event_embeddings` 表（复合 PK: event_id + embedding_model）
- [x] Migration 007 — 7 条新 event_schemas（plan.* + system.drift.alert）
- [x] Qdrant 1.9 容器 + volume
- [x] Scheduler 容器（APScheduler 占位）
- [x] `requirements.txt` 新增 langgraph, qdrant-client, numpy, websockets, prometheus-client, apscheduler
- [x] `config.py` 新增 PLANNING_MODEL, EMBEDDING_* , QDRANT_URL, DRIFT_ALERT_THRESHOLD

### M4: Planning 数据层

- [x] `pulse/models/plan.py` — Plan + PlanTask ORM 模型
- [x] `pulse/schemas/plan.py` — Pydantic schemas
- [x] `pulse/routers/plans.py` — 6 个 CRUD 端点
- [x] `pulse/services/planning_engine.py` — `create_plan_skeleton` + Context 质量判断
- [x] Plan 生命周期：generating → draft → active → completed / abandoned
- [x] 去重：同一 Entity 同时最多一个活跃 Plan

### M5: Planning LangGraph

- [x] `pulse/services/planning_engine.py` — LangGraph 4 节点 StateGraph
  - [x] Node 1: `goal_decomposer` — 目标 → 子目标（deepseek-v4-pro，~8s）
  - [x] Node 2: `task_generator` — 子目标 → 任务（deepseek-v4-flash，~20s）
  - [x] Node 3: `prioritizer` — 任务评分排名（deepseek-v4-flash，~15s）
  - [x] Node 4: `plan_assembler` — 组装最终计划（deepseek-v4-pro，~10s）
- [x] `_parse_json_response` — 鲁棒 JSON 提取（code fence + 括号匹配 + `raw_decode`）
- [x] RQ `create_plan_job` — sync→async 桥接 + 120s 超时 + abandoned writeback
- [x] `pulse/services/ws_manager.py` — WebSocket ConnectionManager + Redis Pub/Sub
- [x] `pulse/routers/ws.py` — `WS /ws/plans/{id}` + `WS /ws/contexts/{id}`
- [x] `asyncio.create_task(subscribe_redis())` on lifespan startup
- [x] E2E 验证：Goal → 45s 内生成 draft Plan 含 scored tasks ✅

### M6: 执行闭环

- [x] `PUT /tasks/{id}/status` → 完整 6 步链路：
  1. UPDATE task status
  2. INSERT event (type: `plan.task.completed`)
  3. Entity Index → Context stale
  4. 查找 active Context
  5. INSERT decision_outcomes (metric_type + metric_value)
  6. 全部 tasks done → Plan status → completed
- [x] E2E 验证：Event + decision_outcomes 正确写入 ✅

### M2: Evolution Loop

- [x] `pulse/models/assessor_drift_log.py` — 漂移检测日志模型
- [x] `pulse/services/drift_detector.py` — 按 assessor_version + decision_type 分组统计
- [x] `pulse/workers/scheduler.py` — 独立 scheduler 容器，APScheduler @ 02:00 UTC + Redis 锁
- [x] `pulse/routers/analytics.py` — 3 个分析端点：
  - [x] `GET /analytics/drift-log`
  - [x] `GET /analytics/model-comparison`
  - [x] `GET /analytics/outcome-summary`（含 null_context_count 数据质量追踪）

### M3: Semantic Pipeline

- [x] `pulse/services/embed_service.py` — SiliconFlow embedding + Qdrant upsert + tracking 表
- [x] `pulse/workers/embed_worker.py` — RQ embed job
- [x] `pulse/routers/search.py` — `GET /events/semantic-search` + `GET /entities/{id}/similar`
- [x] `pulse/routers/ingest.py` — 新增 embed_event 入队（独立于 assessment job）
- [x] E2E 验证：Event → embed dim=1024 → Qdrant → 语义搜索返回结果 ✅

### M7: 前端框架

- [x] shadcn/ui 组件：Button, Card, Badge, Skeleton, Separator, Progress
- [x] 固定侧边栏布局 + 路由高亮
- [x] PageHeader 通用组件
- [x] `lib/api.ts` — API 客户端，封装 15 个后端端点
- [x] 4 个页面：Entities / Plans / Analytics / Search
- [x] 全部中文化
- [x] 编译通过，4 个页面全部 200

---

## 服务运行状态

```
┌──────────────────┬──────┬────────┐
│      服务        │ 端口 │  状态  │
├──────────────────┼──────┼────────┤
│ PostgreSQL 16    │ 5432 │ 运行中 │
│ Redis 7          │ 6379 │ 运行中 │
│ Qdrant 1.9       │ 6333 │ 运行中 │
│ FastAPI API      │ 8000 │ 运行中 │
│ RQ Worker        │ —    │ 运行中 │
│ Scheduler        │ —    │ 运行中 │
│ Next.js 前端     │ 3000 │ 运行中 │
└──────────────────┴──────┴────────┘
```

## API 端点总览（v0.2 共 24 个）

```
# Health
GET  /health

# Ingestion
POST /webhook/{source_type}

# Entities
GET  /entities
GET  /entities/{id}
POST /entities

# Contexts
GET  /contexts/{entity_id}
POST /contexts/{entity_id}/rebuild

# Outcomes
POST /outcomes
GET  /outcomes

# Workflows
GET  /workflows
GET  /workflows/{run_id}

# Schema Registry
GET  /schemas
GET  /schemas/{type}

# ★ Planning (v0.2)
POST /plans
GET  /plans
GET  /plans/{plan_id}
PUT  /plans/{plan_id}/activate
PUT  /plans/{plan_id}/abandon
PUT  /tasks/{task_id}/status

# ★ Analytics (v0.2)
GET  /analytics/drift-log
GET  /analytics/model-comparison
GET  /analytics/outcome-summary

# ★ Semantic Search (v0.2)
GET  /events/semantic-search
GET  /entities/{id}/similar

# WebSocket (v0.2)
WS   /ws/plans/{plan_id}
WS   /ws/contexts/{entity_id}
```

## 已知限制

- DeepSeek 官方 Embedding API 不可用（返回 404），改用 SiliconFlow
- RLS 未启用（连接池冲突），继续显式 `WHERE tenant_id`
- Prometheus `/metrics` 端点未激活（prometheus-client 已安装，待配置）
- Worker 重启后数据库被清空（pgdata volume 持久化已配置）
- LangGraph priorizer 有时输出被截断（token limit 效应），已用 `_parse_json_response` 鲁棒处理

## 下一步 (v0.3)

| 功能 | 优先级 |
|------|--------|
| Plan 规则自动触发（Context 变化满足条件时） | 高 |
| RLS 专项（连接池隔离方案） | 高 |
| WebSocket 替换前端 Context 轮询 | 中 |
| Prometheus `/metrics` 端点激活 | 中 |
| Qdrant `pulse_contexts` Collection | 低 |
| Agent Skill 体系 | 低 |
| Planning Engine 模型 A/B | 低 |
