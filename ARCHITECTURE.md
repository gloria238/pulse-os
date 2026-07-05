# Pulse OS — Architecture

## 概述

Pulse OS 是一个 **信息上下文引擎 (Information Context Engine)**。它从多个数据源摄取事件，用 AI 评估每个事件的业务相关性，然后为每个实体（人、公司、项目等）编译一份可读的上下文摘要。

核心问题它要解决：**"关于这个实体，现在我应该知道什么？"**

## 架构图

```
                    ┌─────────────────┐
                    │   外部源 (push)   │
                    │ GitHub / News /  │
                    │ Manual /SalesAgent│
                    └────────┬────────┘
                             │ POST /webhook/{source_type}
                             ▼
┌──────────────────────────────────────────────────────────────┐
│                     Pulse OS (FastAPI)                        │
│                                                               │
│  ┌─────────┐   ┌──────────┐   ┌───────────┐                 │
│  │ Ingest  │──▶│Normalizer│──▶│ events    │                 │
│  │ (dedup) │   │per source│   │ (INSERT)  │                 │
│  └─────────┘   └──────────┘   └─────┬─────┘                 │
│                                      │ 事务提交后              │
│                              ┌───────▼──────┐                │
│                              │   RQ Queue    │                │
│                              │pulse-default  │                │
│                              └───┬───┬───────┘                │
│                     ┌────────────┘   └──────────┐             │
│                     ▼                            ▼             │
│  ┌──────────────────────┐     ┌───────────────────────┐      │
│  │ Assessment Engine    │     │ Entity Index Manager   │      │
│  │                      │     │                        │      │
│  │ 1. system (rule)     │     │ - upsert index entry   │      │
│  │ 2. AI (DeepSeek)     │     │ - mark context stale   │      │
│  └──────────┬───────────┘     └───────────┬───────────┘      │
│             │                             │                    │
│             ▼                             ▼ (on GET /contexts) │
│  ┌──────────────────┐    ┌────────────────────────────┐       │
│  │ assessments (DB) │    │ Context Compiler             │       │
│  └──────────────────┘    │                              │       │
│                          │ Redis Lock → pull events +   │       │
│                          │ assessments → AI summary     │       │
│                          │ → archive old → insert new   │       │
│                          └──────────────┬───────────────┘       │
│                                         │                       │
│  ┌──────────────────────┐               │                       │
│  │ Workflow Projector   │               │                       │
│  │ (on *.workflow.*)    │               │                       │
│  │ → workflow_runs/steps│               │                       │
│  └──────────────────────┘               │                       │
│                                         ▼                       │
│                              ┌──────────────────┐               │
│                              │ contexts (DB)     │               │
│                              │ + decision_outcomes│              │
│                              └──────────────────┘               │
└──────────────────────────────────────────────────────────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │  Next.js 前端   │
                    │  GET /entities  │
                    │  GET /contexts  │
                    │  POST /outcomes │
                    └─────────────────┘
```

## 数据模型（核心表）

### events — 归一化事件（只追加，不修改）

```
id, tenant_id, type, domain, entities(JSONB), payload(JSONB),
occurred_at, ingested_at, source_type, source_id
```

- 每行代表"发生了什么"
- `type` 必须在 `event_schemas` 注册
- `entities` 是 `[{id, type, name, role}]` JSONB 数组，关联到 `entities` 表

### entities — 被追踪的实体

```
id, tenant_id, type(person|company|project|topic), name, aliases
```

- Entity 可以手动创建，也可以从事件的 entities 字段自动引用
- `aliases` 是 GIN 索引数组，支持别名搜索

### assessments — 事件质量评估

```
id, event_id, assessor_type(system|rule|ai|human), assessment_type,
score(0-1), reason, assessor_version
```

- 每个 Event 至少产生 2 条 Assessment：source_reliability (system) + business_relevance (AI)
- `assessor_version` 必填，用于 v0.2 的 A/B 对比

### contexts — AI 编译的摘要

```
id, tenant_id, anchor_type(entity|topic), anchor_id,
status(fresh|stale|rebuilding|archived), summary, timeline, key_entities,
version, based_on_event_ids, based_on_assessment_ids
```

- 每个 Entity 同一时间只有 1 个活跃 Context（partial unique index）
- Version 递增，旧版直接 archive

### workflow_runs / workflow_steps — v0.1.1 投影

从 `sales.workflow.*` 事件实时投影，记录 SalesAgent Campaign 的完整生命周期。

### decision_outcomes — v0.1.1 信号（Evolution Loop 地基）

```
context_id, context_version, decision_type, outcome_signal,
signal_source(human|system|rule)
```

- v0.1 只做 `outcome_signal` label
- v0.2 加 `metric_type` + `metric_value` 列

## 关键设计决策

### 1. 异步管道而非同步

HTTP 请求里只做 DB 写入 + schema 校验（< 50ms）。Assessment AI 调用、Context 重建都在 RQ Worker 里异步执行。好处：
- 请求不因为 AI 延迟而超时
- Worker 崩溃不丢事件（事件已持久化，Worker 重试即可）
- 批量 Assessment 写入减少 DB 往返

### 2. Redis 锁防并发重建

多个 GET /contexts 请求可能同时触发同一 Entity 的重建。Redis `SET NX EX` 保证只有一个 Worker 执行，其他请求直接返回现有数据或 skip。

### 3. 懒重建 (Lazy Rebuild)

新事件到来时只标记 Context 为 `stale`，不立即重建。等用户下次查询时才触发。好处：
- 高频事件不产生大量无效重建（用户可能不查）
- 重建用的是"最新一批事件"，自然批量

### 4. 去重通过 source_id

`raw_events` 表的 partial unique index `(tenant_id, source_type, source_id) WHERE source_id IS NOT NULL` 保证幂等：
- 相同事件推两次 → 返回 409 / duplicate，不产生新 event
- 无 source_id 的事件不去重（允许重复）

### 5. 租户隔离是显式的

不依赖 RLS，所有查询都显式 `WHERE tenant_id = $1`。`tenant_id` 是所有写函数的第一个参数。

### 6. AI 模型可替换

`config.py` 中的 `DEEPSEEK_BASE_URL` 和 `AI_MODEL` 交换即可切模型。代码全用 OpenAI SDK (`AsyncOpenAI`)，兼容任何 OpenAI-compatible 端点。

## 并发模型

```
HTTP 请求 (FastAPI, async)
  └─ 事务内：INSERT raw_events → validate schema → normalize → INSERT events
      └─ 事务提交
          └─ enqueue RQ job

RQ Worker (sync, 多进程)
  └─ 单线程消费 job
      └─ async 子任务：run_assessments + entity_index + workflow_projector
```

## 前端数据流

```
Next.js 14 (App Router)
  └─ Client Components ("use client")
      ├─ /                    → GET /entities + GET /contexts/{id} (per entity)
      ├─ /entities/[id]       → GET /entities/{id} + GET /contexts/{id}
      │                          + 5s polling (status=building/rebuilding)
      │                          + POST /contexts/{id}/rebuild
      │                          + POST /outcomes
      └─ /workflows           → GET /workflows

next.config.js rewrites: /api/pulse/* → http://localhost:8000/*
```

## 扩展点 (v0.2)

- `decision_outcomes` 加 `metric_type`, `metric_value` → Evolution Loop
- 向量数据库（Qdrant / pgvector）→ 语义搜索
- WebSocket → 实时推送 Context 更新
- Planning Engine → 基于 Context 的自动化决策
