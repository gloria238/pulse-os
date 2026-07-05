# Pulse OS — Progress

## 总体进度

| 阶段 | 状态 | 完成日期 |
|------|------|---------|
| Phase 1: 环境与基础设施 | ✅ 完成 | 2026-07-06 |
| Phase 2: 数据库 Schema | ✅ 完成 | 2026-07-06 |
| Phase 3: 后端核心 (FastAPI) | ✅ 完成 | 2026-07-06 |
| Phase 4: 前端 (Next.js 14) | ✅ 完成 | 2026-07-06 |
| 集成测试 | ⏳ 待 Podman 启动后执行 | — |
| v0.2 | 📋 规划中 | — |

## Phase 1: 环境与基础设施 ✅

- [x] `docker-compose.yml` — 4 服务（postgres, redis, api, worker）+ 内存限制
- [x] `.env.example` + `.env`
- [x] `pulse/Dockerfile` — Python 3.12-slim
- [x] `pulse/requirements.txt` — FastAPI 0.111 + SQLAlchemy 2.0 + RQ 1.16 + openai SDK
- [x] `.gitignore`

## Phase 2: 数据库 Schema ✅

- [x] `alembic.ini` + `alembic/env.py` — async 迁移引擎
- [x] **迁移 001** — 7 张核心表：
  - `raw_events`（带去重 partial unique index）
  - `events`（带 GIN entities 索引）
  - `entities`（带 GIN aliases 索引）
  - `assessments`（CHECK score 0-1, CHECK assessor_type）
  - `event_schemas`
  - `entity_context_index`
  - `contexts`（带 partial unique index: 每 anchor 最多一个 active）
- [x] **迁移 002** — v0.1.1 补充表：
  - `workflow_runs`
  - `workflow_steps`
  - `decision_outcomes`
- [x] **迁移 003** — 12 条 seed event_schemas（GitHub, News, Manual, SalesAgent, Workflow）

## Phase 3: 后端核心 ✅

### 配置 & 基础设施
- [x] `config.py` — pydantic-settings, DeepSeek base_url
- [x] `db.py` — async SQLAlchemy engine + session factory

### Models (9)
- [x] `RawEvent`, `Event`, `Entity`, `Assessment`, `Context`, `EntityContextIndex`, `EventSchema`, `WorkflowRun`, `WorkflowStep`, `DecisionOutcome`

### Schemas (3)
- [x] `event.py` — IngestRequest, IngestResponse, EventSummary/Detail
- [x] `context.py` — ContextResponse（stale/rebuilding/building/fresh 四种状态）
- [x] `outcome.py` — OutcomeCreate, OutcomeResponse

### Routers (6)
- [x] `health.py` — `GET /health`（DB + Redis 检查）
- [x] `ingest.py` — `POST /webhook/{source_type}`（去重 → 校验 → 规范化 → 写入 → RQ 入队）
- [x] `entities.py` — `GET /entities` + `GET /entities/{id}` + `POST /entities`
- [x] `contexts.py` — `GET /contexts/{entity_id}`（building/stale 冷启动逻辑）+ `POST /rebuild`
- [x] `outcomes.py` — `POST /outcomes` + `GET /outcomes`
- [x] `workflows.py` — `GET /workflows` + `GET /workflows/{run_id}` + `GET /schemas`

### Services (5)
- [x] `normalizer.py` — per-source-type 规范化（github/news_rss/manual_input/salesagent）
- [x] `assessment_engine.py` — system 规则（SOURCE_RELIABILITY_MAP）+ AI DeepSeek 评分 + 批量写入
- [x] `context_compiler.py` — Redis 锁 → 拉取 events + assessments → AI 摘要 → archive old → insert new
- [x] `entity_index.py` — upsert index → mark stale
- [x] `workflow_projector.py` — `*.workflow.*` 事件 → workflow_runs/steps 投影

### Workers
- [x] `rq_worker.py` — `process_event_async`（assessments + entity_index + workflow projection）+ `rebuild_context_job`

### 入口
- [x] `main.py` — FastAPI app + lifespan + CORS + router includes

## Phase 4: 前端 ✅

- [x] Next.js 14 App Router + Tailwind
- [x] `/` — Entity 列表 + 类型过滤 + Context status badge
- [x] `/entities/[id]` — 详情 + Context 摘要 + Timeline + 手动 Rebuild + Outcome 信号按钮
- [x] `/workflows` — Workflow Runs 列表 + 成功率
- [x] Context 状态轮询：5s 间隔，fresh/stale 停止
- [x] API 反代：`/api/pulse/*` → `localhost:8000`

## 待验证项（需要环境跑通）

| # | 验收项 | 状态 |
|---|--------|------|
| 1 | `docker-compose up` 后 4 服务 healthy | ⏳ 待 Podman |
| 2 | `POST /webhook/github` → event 写入，重复 source_id → 409 | ⏳ |
| 3 | `GET /contexts/{entity_id}` 首次 → building → 30s 内 → fresh | ⏳ |
| 4 | 新 Event ⇒ Context stale ⇒ GET 返回旧版 + 触发重建 | ⏳ |
| 5 | 并发 10 个重建请求 → DB 只有 1 个 active Context | ⏳ |
| 6 | 不同 tenant_id 数据隔离 | ⏳ |
| 7 | SalesAgent Lead 推进 → 10s 内 Pulse events 有记录 | ⏳ |
| 8 | Relay Worker 重启 → 补发无重复 | ⏳ |
| 9 | Campaign 完整生命周期 → workflow_runs 有记录 | ⏳ |
| 10 | Outcome 按钮 → decision_outcomes 有记录 | ⏳ |
| 11 | 不同 Organization 数据隔离 | ⏳ |

## 已知问题

- **Podman machine init 网络超时** — quay.io（Podman 镜像源）在中国大陆不稳定。需配置镜像代理或换个时间段重试。备选：Docker Desktop。
- `deepseek-chat` 模型别名在 **2026-07-24** 弃用，`config.py` 已改用 `deepseek-v4-flash`

## 下一步 (v0.2)

| 功能 | 优先级 |
|------|--------|
| `decision_outcomes` 加 `metric_type` + `metric_value` | 高 |
| Qdrant/pgvector 向量检索 | 中 |
| WebSocket 推送 Context 更新 | 中 |
| Planning Engine (LangGraph) | 低 |
| PostgreSQL RLS | 低 |
| 前端样式（从 v0.1 的"只看数据"升级到正式 UI） | 低 |
