# Pulse OS — Architecture

## 概述

Pulse OS 是一个 **信息上下文引擎 → 决策系统**。v0.1 实现了从 Event 到 Context 的信息收口，v0.2 跨越到从 Context 到 Plan 的决策生成，并建立了信号到进化的完整闭环。

**核心问题**：v0.1 回答"关于这个实体，现在我应该知道什么？"；v0.2 回答"基于这些信息，我应该做什么？"

## 架构图 (v0.2)

```
                    ┌─────────────────┐
                    │   外部源 (push)   │
                    │ GitHub / News /  │
                    │ Manual /SalesAgent│
                    └────────┬────────┘
                             │ POST /webhook/{source_type}
                             ▼
┌──────────────────────────────────────────────────────────────────────┐
│                     Pulse OS (FastAPI)                                │
│                                                                       │
│  ┌─────────┐   ┌──────────┐   ┌───────────┐                         │
│  │ Ingest  │──▶│Normalizer│──▶│ events    │                         │
│  │ (dedup) │   │per source│   │ (INSERT)  │                         │
│  └─────────┘   └──────────┘   └─────┬─────┘                         │
│                                      │ 事务提交后                      │
│                              ┌───────▼──────┐                        │
│                              │   RQ Queue    │                        │
│                              │pulse-default  │                        │
│                              └───┬───┬───┬───┘                        │
│                     ┌────────────┘   │   └──────────────┐             │
│                     ▼                ▼                   ▼            │
│  ┌──────────────────────┐ ┌──────────────┐ ┌───────────────────────┐ │
│  │ Assessment Engine    │ │ Entity Index │ │ Embed Worker (v0.2)   │ │
│  │                      │ │ Manager      │ │                        │ │
│  │ 1. system (rule)     │ │              │ │ SiliconFlow → Qdrant   │ │
│  │ 2. AI (DeepSeek)     │ │ - upsert     │ │ event_embeddings       │ │
│  └──────────┬───────────┘ │ - mark stale │ └───────────┬───────────┘ │
│             │             └──────┬───────┘             │             │
│             ▼                    ▼                     ▼             │
│  ┌──────────────────┐ ┌────────────────────────────────────────────┐ │
│  │ assessments (DB) │ │          Context Compiler                   │ │
│  └──────────────────┘ │ Redis Lock → pull events + assessments     │ │
│                       │ → AI summary → archive old → insert new    │ │
│                       └──────────────┬─────────────────────────────┘ │
│                                      │                               │
│  ┌──────────────────────┐           │                                │
│  │ Workflow Projector   │           │                                │
│  │ (on *.workflow.*)    │           │                                │
│  │ → workflow_runs/steps│           │                                │
│  └──────────────────────┘           ▼                                │
│                          ┌──────────────────┐                        │
│                          │ contexts (DB)     │                        │
│                          │ + decision_outcomes│                      │
│                          └────────┬─────────┘                        │
│                                   │                                  │
│  ★ v0.2 NEW LAYERS ★             │                                  │
│  ┌────────────────────────────────┼──────────────────────────────────┤
│  │                    PLANNING ENGINE                                 │
│  │  POST /plans                                                      │
│  │    └─ RQ ─▶ LangGraph 4-Node StateGraph                          │
│  │        ├─ [1] goal_decomposer  (deepseek-v4-pro)                  │
│  │        ├─ [2] task_generator   (deepseek-v4-flash)                │
│  │        ├─ [3] prioritizer      (deepseek-v4-flash)                │
│  │        └─ [4] plan_assembler   (deepseek-v4-pro)                  │
│  │    └─ Redis Pub/Sub → WebSocket → 前端实时进度                     │
│  │  plans + plan_tasks 表                                            │
│  └───────────────────────────────────────────────────────────────────┤
│                                   │                                  │
│  ┌────────────────────────────────┼──────────────────────────────────┤
│  │                    EXECUTION CLOSED LOOP (M6)                      │
│  │  PUT /tasks/{id}/status                                           │
│  │    └─ UPDATE task → INSERT Event → Context stale                  │
│  │    └─ INSERT decision_outcomes (metric_type + metric_value)       │
│  └───────────────────────────────────────────────────────────────────┤
│                                   │                                  │
│  ┌────────────────────────────────┼──────────────────────────────────┤
│  │                    EVOLUTION LOOP (M2)                             │
│  │  Scheduler (每日 02:00 UTC)                                       │
│  │    └─ Drift Detector → assessor_drift_log                        │
│  │  GET /analytics/drift-log | /model-comparison | /outcome-summary  │
│  └───────────────────────────────────────────────────────────────────┤
│                                   │                                  │
│  ┌────────────────────────────────┼──────────────────────────────────┤
│  │                    SEMANTIC PIPELINE (M3)                          │
│  │  Event → SiliconFlow Embedding → Qdrant upsert                    │
│  │  GET /events/semantic-search  (向量搜索)                           │
│  │  GET /entities/{id}/similar   (相似实体推荐)                        │
│  └───────────────────────────────────────────────────────────────────┘
│                                   │                                  │
└───────────────────────────────────┼──────────────────────────────────┘
                                    ▼
                           ┌─────────────────┐
                           │  Next.js 前端   │
                           │  4 页面 + WS    │
                           │  shadcn/ui Zinc │
                           └─────────────────┘
```

## 数据模型（全部表）

### v0.1 核心表（不变）

- **raw_events** — 原始事件，partial unique index 去重
- **events** — 归一化事件，追加不修改
- **entities** — 被追踪实体，GIN aliases 索引
- **assessments** — 事件质量评估，`assessor_version` 必填
- **event_schemas** — 事件类型注册表（17 条 seed）
- **contexts** — AI 编译摘要，partial unique index（每 anchor 一个 active）
- **entity_context_index** — 反向索引

### v0.1.1 补充表（不变）

- **workflow_runs / workflow_steps** — Campaign 生命周期投影
- **decision_outcomes** — 信号表（v0.2 新增 `metric_type` + `metric_value` 列，`context_id` 改为 nullable）

### v0.2 新增表

- **plans** — 计划，partial unique index（每 entity 一个 active），status: generating→draft→active→completed/abandoned
- **plan_tasks** — 计划任务，status: pending→in_progress→done/skipped/failed
- **assessor_drift_log** — 漂移检测日志，每日 Cron 写入
- **event_embeddings** — Embedding tracking 表，复合 PK `(event_id, embedding_model)`

## 关键设计决策

### 1. 异步管道而非同步

HTTP 请求里只做 DB 写入 + schema 校验（< 50ms）。Assessment AI 调用、Context 重建、Plan 生成、Embedding 全部在 RQ Worker 里异步执行。

### 2. Redis 锁防并发

Context 重建：`SET NX EX 90s`。Plan 生成通过 `idx_plans_entity_active` 唯一索引保证。Scheduler 每日任务：`SET NX EX 3600`。

### 3. 懒重建 (Lazy Rebuild)

新事件到来只标记 Context `stale`，用户 GET 时才触发重建。Plan 生成同理——POST /plans 入队前检查 Context 质量，缺失时先重建 Context 再延迟 30s 触发 Plan 生成。

### 4. LangGraph 线性链

4 个 Node 顺序执行，不分支。Node 1/4 用 `deepseek-v4-pro`（高质量推理），Node 2/3 用 `deepseek-v4-flash`（快速+低成本）。每个 Node 完成后通过 Redis Pub/Sub 推送进度到 WebSocket。

### 5. Worker → WebSocket IPC：Redis Pub/Sub

RQ Worker 与 FastAPI 进程隔离，通过 Redis `psubscribe("plan:*:progress")` 桥接。FastAPI lifespan 启动时 `asyncio.create_task` 订阅。

### 6. 语义索引独立于核心管道

Embedding 失败不影响 Event Ingestion。Embed Worker 是独立的 RQ Job，embed 报错只 log，不回滚 Event 写入。

### 7. 租户隔离是显式的

不依赖 RLS（连接池冲突未解决），所有查询显式 `WHERE tenant_id = $1`。

## 并发模型

```
HTTP 请求 (FastAPI, async)
  └─ 事务内：INSERT raw_events → validate → normalize → INSERT events
      └─ 事务提交 → enqueue RQ jobs:
          ├─ process_event_async (assessments + entity_index + workflow)
          └─ embed_event_job (SiliconFlow → Qdrant)

RQ Worker (sync, 单进程 per container)
  └─ 单线程消费 job → asyncio.run() → async 子任务
      ├─ process_event_async
      ├─ rebuild_context_job
      ├─ create_plan_job (LangGraph 4-node, timeout 120s)
      └─ embed_event_job

Scheduler (独立容器, 单实例)
  └─ APScheduler → daily_drift_check @ 02:00 UTC
      └─ Redis lock 防重
```

## 前端架构

```
Next.js 14 (App Router) + shadcn/ui (Zinc)
  └─ 固定侧边栏布局（220px + main）
      ├─ /entities      — 实体列表 + 类型过滤 + Context badge
      ├─ /entities/[id] — 详情 + Context 摘要 + Timeline + 重建 + Outcome 反馈
      ├─ /plans         — Plan 列表 + 进度条
      ├─ /plans/[id]    — Plan 详情 + Task 管理（播放/完成/跳过）
      ├─ /analytics     — 漂移告警面板 + 信号统计
      └─ /search        — 语义搜索

next.config.js rewrites: /api/pulse/* → http://localhost:8000/*
```

## 扩展点 (v0.3)

- RLS 专项（连接池隔离方案确定后）
- Plan 规则自动触发（积累手动触发数据后）
- Qdrant `pulse_contexts` Collection（Context 语义搜索）
- WebSocket 替换 Context 轮询（WS 端点已就绪）
- Prometheus `/metrics` 端点激活（prometheus-client 已安装）
