# Pulse OS v0.2 PRD
## Planning Engine · Evolution Loop · 语义智能

---

**文档版本**：v0.2.0-draft  
**状态**：Draft  
**前置版本**：v0.1.0（已完成）· v0.1.1（已完成）  
**最后更新**：2026-07

---

## 目录

1. [v0.2 定位与核心命题](#一v02-定位与核心命题)
2. [v0.1/v0.1.1 给了我们什么（起点盘点）](#二v01v011-给了我们什么起点盘点)
3. [整体架构变化](#三整体架构变化)
4. [Feature 1：Planning Engine（最高优先级）](#四feature-1planning-engine最高优先级)
5. [Feature 2：Evolution Loop 完整闭环](#五feature-2evolution-loop-完整闭环)
6. [Feature 3：语义智能（Qdrant）](#六feature-3语义智能qdrant)
7. [Feature 4：基础设施补齐](#七feature-4基础设施补齐)
8. [数据模型变更](#八数据模型变更)
9. [API 变更一览](#九api-变更一览)
10. [技术栈变更](#十技术栈变更)
11. [v0.2 边界定义（Out of Scope）](#十一v02-边界定义out-of-scope)
12. [实施顺序与里程碑](#十二实施顺序与里程碑)

---

## 一、v0.2 定位与核心命题

**v0.1 解决的问题**：信息收口与 Context 生成
> 把分散的 Event 变成围绕 Entity 的结构化 Context

**v0.2 解决的问题**：Context 到 Plan，信号到进化
> 把 Context 变成可执行的 Plan；把执行结果变成信号，推动系统自我进化

v0.2 是 Pulse OS 从"信息系统"到"决策系统"的跨越。三件事同时推进：

| 方向 | 具体内容 | 为什么现在做 |
|------|---------|------------|
| **Planning Engine** | LangGraph 4 步推理链：Goal → Sub-goals → Tasks → Plan | v0.1 Context 层已成熟，有了足够的信息基础驱动 Planning |
| **Evolution Loop** | Loop 2 漂移检测 + Loop 3 模型 A/B | v0.1.1 已建 decision_outcomes，现在补上分析层 |
| **语义智能** | Qdrant + Event 向量索引 + 语义搜索 | v0.1 GIN 索引只能做结构化过滤，语义查询是下一层能力 |

**v0.2 不是对 v0.1 的重写**。三层不可变数据模型（Fact / Assessment / Context）、所有现有 API、SalesAgent Outbox 桥接——全部保留不动。v0.2 是往上加层，不是推倒重来。

---

## 二、v0.1/v0.1.1 给了我们什么（起点盘点）

### 已有能力（v0.2 完全不改动）

| 能力 | 位置 |
|------|------|
| 三层不可变数据模型（Fact / Assessment / Context） | `pulse/models/` |
| Event Ingestion，GIN 索引，`source_id` 去重机制 | `routers/ingest.py` |
| Assessment Engine（system + ai，批量异步，`assessor_version` 必填） | `services/assessment_engine.py` |
| Context Compiler（Redis NX 锁，stale 机制，`version` 递增） | `services/context_compiler.py` |
| Entity Index（反向映射，stale 触发，懒重建） | `services/entity_index.py` |
| Workflow Projector（Campaign + HITL 投影，幂等） | `services/workflow_projector.py` |
| `tenant_id` 一等公民化（顶层列 + 所有查询显式过滤） | 全部核心表 |
| `decision_outcomes` 表（Loop 1 地基，label 信号 + 人工 UI） | `models/decision_outcome.py` |
| SalesAgent Outbox 桥接（TypeScript ↔ Python，REST API 隔离） | `salesagent/worker/outboxRelay.ts` |
| Dashboard 基础（Entity 列表 + Context 查看 + 手动信号按钮） | `frontend/app/` |

### v0.1.1 预留、v0.2 正式激活

| 预留项 | 激活内容 |
|--------|---------|
| `decision_outcomes` 表结构（`outcome_detail JSONB` 宽松） | 新增 `metric_type` + `metric_value` 两列 |
| `contexts.version` 字段（每次重建 +1） | Plan 的 `context_version` 溯源 + Loop 3 A/B 分析 |
| `assessments.assessor_version` 必填 | 漂移检测分组键 + Loop 3 模型对比 |
| Qdrant（v0.1 明确 Out of Scope） | v0.2 引入，Event 语义索引 + Context 语义查询 |
| PostgreSQL RLS（v0.1.1 Out of Scope） | v0.2 正式开启 |
| WebSocket（v0.1 Out of Scope） | v0.2 替换前端轮询 |

---

## 三、整体架构变化

**v0.1 数据流（单向）**：

```
Source → Event → Assessment → Context → Dashboard / API
```

**v0.2 数据流（双向闭环）**：

```
Source → Event → Assessment → Context ──────────────────┐
    ↑                                                   ↓
    │                                        Planning Engine (LangGraph)
    │                                                   ↓
    │                                               Plan / Task
    │                                                   ↓
    └──── Plan 执行结果写回 Event ←── Task 执行（SalesAgent / Human）
                    ↓
            decision_outcomes
            (metric_type / metric_value)
                    ↓
         assessor_drift_log (Loop 2)
         Model A/B Compare (Loop 3)
```

**五层架构（v0.2 最终形态）**：

```
┌─────────────────────────────────────────────────────────────────────┐
│  SOURCE LAYER                                                       │
│  GitHub │ SalesAgent │ Manual │ Plan Execution (新增)               │
└──────────────────────────────┬──────────────────────────────────────┘
                               ↓
┌─────────────────────────────────────────────────────────────────────┐
│  FACT LAYER（Event）                                                 │
│  raw_events + events，Append-only，GIN + Qdrant 双索引（新增 Qdrant） │
└───────────┬──────────────────┬────────────────────────────────────-─┘
            ↓                  ↓
┌──────────────────┐ ┌─────────────────────────────────────────────────┐
│  ASSESSMENT      │ │  ENTITY INDEX + Qdrant 语义索引（新增）            │
│  LAYER           │ └──────────────────────┬──────────────────────────┘
└──────────┬───────┘                        │
           └───────────────┬────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────────────┐
│  CONTEXT LAYER                                                      │
│  唯一动态层，Cache + 状态机，新增语义搜索端点                            │
└──────────────────────────┬──────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────────────┐
│  ★ PLANNING ENGINE（v0.2 新增核心层）                                 │
│  Goal → LangGraph 4步推理 → Plan + Tasks                            │
│  plans + plan_tasks 表，WebSocket 进度推送                            │
└──────────────────────────┬──────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────────────┐
│  DECISION + EVOLUTION LAYER                                         │
│  Dashboard │ REST API │ Loop 2 漂移检测 │ Loop 3 模型 A/B            │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 四、Feature 1：Planning Engine（最高优先级）

### 4.1 核心命题

Planning Engine 接收两个输入：
- **Entity**（+ 该 Entity 最新的 Context）
- **Goal**（对这个 Entity 想达成什么）

输出一个结构化 **Plan**，含目标分解、具体任务、优先级评分、时间估算、依赖关系。

这是上轮讨论明确的"最大缺口"——v0.1 架构图第 4 层 Goal Decomposition → Task Generation → Prioritization & Scoring → Plan Assembly，v0.1 完全没有这一层。

### 4.2 LangGraph 推理链设计（4 步）

```
Goal Input
    ↓
[Node 1] goal_decomposer
    输入: goal + context.summary + context.key_entities + entity.attributes
    输出: sub_goals[]（3-7 个，每个带描述、优先权重、关联实体）
    模型: claude-sonnet（需要质量，不是 haiku）
    ↓
[Node 2] task_generator
    输入: sub_goals[] + context.timeline + entity.type
    输出: tasks[]（每个 sub_goal 展开 1-3 个具体可执行 Task）
    模型: claude-sonnet
    ↓
[Node 3] prioritizer
    输入: tasks[] + assessments（business_relevance 分）+ workflow_runs（历史成功率）
    输出: scored_tasks[]（priority_score + confidence_score，0-1 范围）
    模型: 规则引擎优先（基于 Assessment 分数加权），AI 补充说明
    ↓
[Node 4] plan_assembler
    输入: scored_tasks[] + tenant constraints
    输出: 完整 Plan（任务有序，依赖标注，estimated_effort，overall_confidence）
    模型: claude-sonnet
```

**StateGraph 结构**：

```python
class PlanningState(TypedDict):
    tenant_id: str
    entity: dict           # Entity 基本信息
    context: dict          # 最新 Context（summary + timeline + key_entities）
    goal: str              # 用户输入的目标
    sub_goals: list[dict]  # Node 1 输出
    tasks: list[dict]      # Node 2 输出
    scored_tasks: list[dict]  # Node 3 输出
    plan: dict             # Node 4 输出（最终结果）

graph = StateGraph(PlanningState)
graph.add_node("goal_decomposer", decompose_goal)
graph.add_node("task_generator", generate_tasks)
graph.add_node("prioritizer", prioritize_tasks)
graph.add_node("plan_assembler", assemble_plan)

graph.set_entry_point("goal_decomposer")
graph.add_edge("goal_decomposer", "task_generator")
graph.add_edge("task_generator", "prioritizer")
graph.add_edge("prioritizer", "plan_assembler")
graph.set_finish_point("plan_assembler")
```

### 4.3 架构隔离原则（保护 TypeScript）

**LangGraph 跑在哪里**：在 Python Pulse 内部，`services/planning_engine.py`，不是独立服务。LangGraph 是 Pulse 的内部实现细节，对外只暴露 REST API。

**SalesAgent 如何调用**：`POST /plans`（REST）→ 得到 `plan_id` → WebSocket 监听生成进度 → `GET /plans/{plan_id}` 拿完整结果。SalesAgent 的 TypeScript 代码不接触 LangGraph、不接触 Python 内部，完全隔离。

**Multi-Agent 模式的正确解读**：LangGraph 的 4 个 Node = 4 个专职子 Agent，各自有 prompt、有输入输出约定，通过 StateGraph 共享状态协同工作。未来每个 Node 可以换不同模型（decomposer 用 Sonnet，prioritizer 用规则，assembler 用 Opus），这就是多 Agent 编排。外部的 SalesAgent、Human、未来其他 Processor，都是通过 REST API 与 Pulse 交互，是"外部 Agent"，不是 LangGraph 内部节点。

### 4.4 Plan 生命周期

```
generating → draft → active → completed
                            → abandoned
```

- `generating`：LangGraph 推理链正在运行（RQ 异步任务）
- `draft`：生成完毕，等待用户确认（用户可以修改 task 的优先级、指派人）
- `active`：用户确认，tasks 开始执行
- `completed`：所有 tasks 都 `done` 或 `skipped`
- `abandoned`：用户放弃这个 Plan

### 4.5 Plan 执行闭环（最关键的设计）

Plan 不是终点，是循环的起点：

```
Task 执行完成（SalesAgent 调用 PUT /tasks/{id}/status）
    ↓
Pulse 自动写入一条 Event（type: "plan.task.completed"，domain: "workflow"）
    ↓
Entity Index 触发 Context stale 重建（复用已有 stale 机制）
    ↓
写入 decision_outcomes（
    decision_type: "plan.task.completion",
    metric_type: "task_completion_rate",
    metric_value: task的实际结果评分
）
    ↓
Loop 2 漂移检测使用这条 metric 信号
```

这样，Planning Engine 的输出质量就被量化在 decision_outcomes 中，系统能"看到"自己生成的 Plan 有多少 Task 实际被成功执行，而不只是生成了多少 Plan。

### 4.6 触发方式（v0.2 范围）

| 触发方式 | 优先级 |
|---------|-------|
| 手动：Dashboard 在 Entity 页面填写 Goal，点击"生成计划" | v0.2 做 |
| API 调用：`POST /plans`，SalesAgent 或其他系统自动触发 | v0.2 做 |
| 规则自动触发（Context 变化满足条件时自动生成 Plan） | v0.3 预留 |

Plan 生成是**异步**的（RQ 队列），API 立即返回 `{plan_id, status: "generating"}`，前端通过 WebSocket 接收生成进度（替代轮询）。

---

## 五、Feature 2：Evolution Loop 完整闭环

### 5.1 三层闭环状态

| 循环 | 时间尺度 | v0.1.1 状态 | v0.2 做什么 |
|------|---------|------------|-----------|
| **Loop 1**：人工反馈 | 秒到小时 | ✅ 完成（label 信号 UI + decision_outcomes 写入） | 不新增功能，保持稳定 |
| **Loop 2**：漂移检测 | 天到周 | ❌ 缺失 | **新增 assessor_drift_log + 每日 Cron** |
| **Loop 3**：模型 A/B | 周到月 | 结构已有（assessor_version 字段），但无分析界面 | **新增 Analytics API + Dashboard 面板** |

### 5.2 Loop 2：漂移检测

**核心逻辑**：定期检查某个 `assessor_version` 打出的 Assessment，在后续人工核验（Loop 1 的 `outcome_signal = 'negative'`）中被推翻的比率。比率超过阈值 → 这个 assessor 已经漂移，需要人工干预。

**新增表**：`assessor_drift_log`

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | UUID | PK |
| `tenant_id` | UUID | 租户 |
| `assessor_version` | VARCHAR | 被检测的 assessor（如 `claude-haiku-20240307`） |
| `decision_type` | VARCHAR | 决策类型（如 `lead.qualify`） |
| `period_start` / `period_end` | TIMESTAMPTZ | 统计窗口（过去 7 天） |
| `total_signals` | INTEGER | 该窗口内的信号总数 |
| `human_override_count` | INTEGER | 被人工判负的条数 |
| `drift_rate` | NUMERIC(5,4) | `human_override_count / total_signals` |
| `alert_threshold` | NUMERIC(5,4) | 默认 0.30，可按租户配置 |
| `is_alert` | BOOLEAN | `drift_rate > alert_threshold` 时为 TRUE |
| `computed_at` | TIMESTAMPTZ | 计算时间 |

**每日 Cron 任务**（RQ scheduled job，02:00 UTC）：
1. 对每个 tenant，按 `(assessor_version, decision_type)` 分组统计 `decision_outcomes`
2. 计算过去 7 天的 `drift_rate`
3. 写入 `assessor_drift_log`（`is_alert = drift_rate > alert_threshold`）
4. Dashboard 显示折线图（x 轴时间，y 轴漂移率）+ 超阈值 badge

**设计原则**：漂移检测只产生数据，不自动调参。运营人员看到告警后，自己决定：调整规则参数、换模型版本、提高人工审核频率。这是有意识的决策，不是系统自动乱动。

### 5.3 Loop 3：模型 A/B 对比

**不新增表**，复用已有结构。按 `assessor_version` + `decision_type` 分组统计 `decision_outcomes`：

```sql
SELECT
    assessor_version,
    decision_type,
    COUNT(*) AS total,
    SUM(CASE WHEN outcome_signal = 'positive' THEN 1 ELSE 0 END) AS positive_count,
    ROUND(AVG(CASE WHEN outcome_signal = 'positive' THEN 1.0 ELSE 0 END), 4) AS positive_rate,
    AVG(metric_value) AS avg_metric_value      -- v0.2 新增列，见 5.4
FROM decision_outcomes
WHERE tenant_id = $1
  AND decision_type = $2
  AND signaled_at > NOW() - INTERVAL '30 days'
GROUP BY assessor_version, decision_type
ORDER BY positive_rate DESC;
```

**使用方式**：换新模型版本后，在 `assessments` 里带上新的 `assessor_version`，30 天后回来看这张对比表，用真实业务数据决定是否全量切换。这是"免费的 A/B 测试"，因为 v0.1 已经把 `assessor_version` 设为必填。

### 5.4 decision_outcomes metric 升级

```sql
ALTER TABLE decision_outcomes
    ADD COLUMN metric_type  VARCHAR(50),      -- "conversion_rate" | "task_completion" | "revenue_impact" | ...
    ADD COLUMN metric_value NUMERIC(12,4);    -- 量化数值，NULL 表示只有 label 信号
```

**两者并存原则**：
- `outcome_signal`（label）= Loop 1 人工信号，永远保留
- `metric_value` = Loop 2/3 量化分析，Loop 2 的 Cron 和 Plan 执行回路会填写，不强制要求 Loop 1 写入

---

## 六、Feature 3：语义智能（Qdrant）

### 6.1 引入理由

v0.1 的查询只能做结构化过滤（GIN 索引 + SQL WHERE）。当用户想问：
- "找和这个 Lead 情况最相似的历史案例"
- "最近有哪些 Event 和 AI 监管相关"
- "这两个实体是同一家公司吗"（别名模糊匹配）

GIN 索引无法回答。v0.2 引入 Qdrant 解决语义查询，PostgreSQL 继续做结构化查询——两者并存，不替换。

### 6.2 Qdrant Collection 设计

**Collection: `pulse_events`**（v0.2 主 Collection）

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | string | = `event.id`（UUID） |
| `vector` | float[1536] | `text-embedding-3-small` 生成 |
| `payload.tenant_id` | string | Qdrant filter 键，隔离租户 |
| `payload.event_type` | string | 过滤用 |
| `payload.domain` | string | 过滤用 |
| `payload.entity_ids` | string[] | 过滤用 |
| `payload.occurred_at` | integer | Unix timestamp，范围过滤 |

**Embedding 内容**：`event.type + " " + event.domain + " " + JSON.stringify(event.payload)`（不含 tenant 信息，向量本身无租户语义，隔离用 Qdrant filter 实现）

**Collection: `pulse_contexts`**（v0.2 后期，按需开启）

Context summary 的语义搜索需求确认后再开，v0.2 先只做 `pulse_events`，不要过早扩展。

### 6.3 Embedding Pipeline

**触发点**：Event Ingestion 完成后，在 RQ 里新增 `embed_event` 任务（独立于 Assessment Worker，不影响原有流程）。

```python
# workers/embed_worker.py

async def embed_event(tenant_id: UUID, event_id: UUID):
    event = await db.get_event(event_id)
    text = f"{event.type} {event.domain} {json.dumps(event.payload)}"

    # OpenAI text-embedding-3-small 或 Voyage voyage-2
    embedding = await embedding_client.embed(text)

    qdrant_client.upsert(
        collection_name="pulse_events",
        points=[PointStruct(
            id=str(event_id),
            vector=embedding,
            payload={
                "tenant_id": str(tenant_id),
                "event_type": event.type,
                "domain": event.domain,
                "entity_ids": [ref["id"] for ref in event.entities],
                "occurred_at": int(event.occurred_at.timestamp()),
            }
        )]
    )

    # 记录 tracking（用于补 index 历史数据）
    await db.create_event_embedding_record(event_id, tenant_id, embedding_model="text-embedding-3-small")
```

**Tracking 表**（PostgreSQL，轻量）：用于知道哪些 Event 已被 index，方便批量补跑历史数据。

### 6.4 语义 API

**新增**：`GET /events/semantic-search`

```
参数：
  q          string  自然语言查询（必填）
  tenant_id  UUID    必填
  limit      int     默认 10，最大 50
  domain     string  可选过滤
  entity_id  UUID    可选，只查该实体相关的事件

返回：
  [{event_id, score, event_type, domain, occurred_at, payload_snippet}]
```

**新增**：`GET /entities/{id}/similar`

```
返回与该 Entity 语义最相似的其他 Entity 列表
实现：取该 Entity 最近 20 个 Event 的向量，平均后做 Qdrant 最近邻查询
过滤：排除同一 Entity，同 tenant 内查询

返回：
  [{entity_id, entity_name, entity_type, similarity_score}]
```

### 6.5 Entity 去重辅助升级

v0.1 实体识别：精确匹配 aliases（PostgreSQL GIN）。

v0.2 升级：精确匹配失败时，fallback 到 Qdrant 相似度查询（score > 0.85 视为候选，人工确认后合并别名）。这不是自动合并，是"建议候选"，最终由人工决定。

---

## 七、Feature 4：基础设施补齐

### 7.1 PostgreSQL RLS（正式开启）

v0.1.1 说"边际成本很低，但不作为验收标准"，v0.2 正式完成。

```sql
-- 全部核心表开启 RLS
ALTER TABLE raw_events          ENABLE ROW LEVEL SECURITY;
ALTER TABLE events              ENABLE ROW LEVEL SECURITY;
ALTER TABLE entities            ENABLE ROW LEVEL SECURITY;
ALTER TABLE assessments         ENABLE ROW LEVEL SECURITY;
ALTER TABLE contexts            ENABLE ROW LEVEL SECURITY;
ALTER TABLE entity_context_index ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow_runs       ENABLE ROW LEVEL SECURITY;
ALTER TABLE decision_outcomes   ENABLE ROW LEVEL SECURITY;
ALTER TABLE assessor_drift_log  ENABLE ROW LEVEL SECURITY;
ALTER TABLE plans               ENABLE ROW LEVEL SECURITY;   -- v0.2 新表
ALTER TABLE plan_tasks          ENABLE ROW LEVEL SECURITY;   -- v0.2 新表
ALTER TABLE event_embeddings    ENABLE ROW LEVEL SECURITY;   -- v0.2 新表

-- 统一策略模板（每张表各一条）
CREATE POLICY tenant_isolation ON events
    USING (tenant_id = current_setting('app.tenant_id')::UUID);
-- 其他表同理，policy 名改为对应表名
```

**应用层配合**（每次 DB session 开始时执行）：

```python
await session.execute(
    text("SET LOCAL app.tenant_id = :tid"),
    {"tid": str(request_tenant_id)}
)
```

**保留应用层过滤**：RLS 是最后一道防线，应用层的 `WHERE tenant_id = $1` 继续保留（defense in depth，任一层失效还有另一层兜底）。

### 7.2 WebSocket（替换前端轮询）

**端点**：`ws://host/ws/contexts/{entity_id}?tenant_id={tid}`

| 消息类型 | 触发时机 | 内容 |
|---------|---------|------|
| `context.stale` | Entity 新 Event 写入后 | `{status: "stale", entity_id}` |
| `context.rebuilding` | Compiler Worker 开始重建 | `{status: "rebuilding"}` |
| `context.fresh` | 重建完成 | `{status: "fresh", context: {...}}` |

**端点**：`ws://host/ws/plans/{plan_id}?tenant_id={tid}`

| 消息类型 | 触发时机 | 内容 |
|---------|---------|------|
| `plan.progress` | LangGraph 每个 Node 完成后 | `{node: "task_generator", status: "done", progress: 0.5}` |
| `plan.ready` | plan_assembler 完成 | `{status: "draft", plan_id}` |
| `plan.error` | 推理链出错 | `{error: "..."}` |

**实现**：FastAPI 原生 WebSocket + 内存 ConnectionManager（key = entity_id 或 plan_id）。不引入新依赖，starlette 已有支持。

**前端变更**：移除 `setInterval` 轮询代码，改为 WebSocket 连接 + 断线重连逻辑。

### 7.3 Prometheus Metrics（激活 v0.1 预留端点）

v0.1 已有 `/health` 预留，v0.2 新增 `/metrics`（Prometheus 格式）：

| 指标 | 类型 | 说明 |
|------|------|------|
| `pulse_events_ingested_total` | Counter | 摄入事件总数（by tenant, source_type） |
| `pulse_context_rebuild_duration_seconds` | Histogram | Context 重建耗时 |
| `pulse_planning_duration_seconds` | Histogram | Plan 生成总耗时（4 个 Node 合计） |
| `pulse_planning_node_duration_seconds` | Histogram | 单个 LangGraph Node 耗时（by node） |
| `pulse_assessor_drift_rate` | Gauge | 各 assessor_version 的漂移率 |
| `pulse_qdrant_index_lag` | Gauge | 未 index 的 Event 数量（embedding 积压） |

---

## 八、数据模型变更

### 迁移 004：Evolution Loop 升级

```sql
-- 004_evolution_loop_upgrade.sql

-- decision_outcomes 新增 metric 列（向后兼容，nullable）
ALTER TABLE decision_outcomes
    ADD COLUMN metric_type  VARCHAR(50),
    ADD COLUMN metric_value NUMERIC(12,4);

CREATE INDEX idx_outcomes_metric_type
    ON decision_outcomes(tenant_id, metric_type, signaled_at DESC);

-- 漂移检测日志表
CREATE TABLE assessor_drift_log (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id            UUID         NOT NULL,
    assessor_version     VARCHAR(50)  NOT NULL,
    decision_type        VARCHAR(100) NOT NULL,
    period_start         TIMESTAMPTZ  NOT NULL,
    period_end           TIMESTAMPTZ  NOT NULL,
    total_signals        INTEGER      NOT NULL DEFAULT 0,
    human_override_count INTEGER      NOT NULL DEFAULT 0,
    drift_rate           NUMERIC(5,4) NOT NULL DEFAULT 0,
    alert_threshold      NUMERIC(5,4) NOT NULL DEFAULT 0.30,
    is_alert             BOOLEAN      NOT NULL DEFAULT FALSE,
    computed_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_drift_log_tenant_assessor
    ON assessor_drift_log(tenant_id, assessor_version, period_start DESC);
CREATE INDEX idx_drift_log_alerts
    ON assessor_drift_log(tenant_id, is_alert) WHERE is_alert = TRUE;
```

### 迁移 005：Planning Engine 数据模型

```sql
-- 005_planning_engine.sql

CREATE TABLE plans (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id          UUID         NOT NULL,
    anchor_entity_id   UUID         NOT NULL REFERENCES entities(id),
    context_id         UUID         NOT NULL REFERENCES contexts(id),
    context_version    INTEGER      NOT NULL,    -- 溯源：用哪个版本的 Context 生成的 Plan
    goal               TEXT         NOT NULL,    -- 用户输入的原始目标
    sub_goals          JSONB        NOT NULL DEFAULT '[]',  -- Node 1 输出
    status             VARCHAR(20)  NOT NULL DEFAULT 'generating'
                       CHECK (status IN ('generating','draft','active','completed','abandoned')),
    overall_confidence NUMERIC(4,3),              -- Node 4 输出的整体置信度
    generated_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    activated_at       TIMESTAMPTZ,               -- 用户确认并激活
    completed_at       TIMESTAMPTZ,
    based_on_event_ids UUID[]       DEFAULT '{}'  -- 生成 Plan 时参考的 Event 列表
);
CREATE INDEX idx_plans_tenant_entity ON plans(tenant_id, anchor_entity_id, status);
CREATE INDEX idx_plans_context       ON plans(context_id);
CREATE INDEX idx_plans_status        ON plans(tenant_id, status, generated_at DESC);

CREATE TABLE plan_tasks (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    plan_id            UUID         NOT NULL REFERENCES plans(id),
    tenant_id          UUID         NOT NULL,
    title              TEXT         NOT NULL,
    description        TEXT,
    priority_score     NUMERIC(4,3) NOT NULL DEFAULT 0.5,  -- Node 3 输出
    confidence_score   NUMERIC(4,3) NOT NULL DEFAULT 0.5,  -- Node 3 输出
    step_order         INTEGER      NOT NULL,    -- 展示顺序（非强依赖）
    dependencies       UUID[]       DEFAULT '{}',  -- 依赖的其他 plan_task.id
    assigned_processor VARCHAR(50),              -- "salesagent" | "human" | ...
    estimated_effort   VARCHAR(50),              -- "2h" | "1d" | "1w"
    status             VARCHAR(20)  NOT NULL DEFAULT 'pending'
                       CHECK (status IN ('pending','in_progress','done','skipped','failed')),
    started_at         TIMESTAMPTZ,
    completed_at       TIMESTAMPTZ,
    execution_event_id UUID         REFERENCES events(id)  -- Task 执行后写回的 Pulse Event
);
CREATE INDEX idx_plan_tasks_plan   ON plan_tasks(plan_id, step_order);
CREATE INDEX idx_plan_tasks_tenant ON plan_tasks(tenant_id, status);
CREATE INDEX idx_plan_tasks_processor ON plan_tasks(assigned_processor, status)
    WHERE assigned_processor IS NOT NULL;
```

### 迁移 006：语义索引 Tracking

```sql
-- 006_embedding_tracking.sql

CREATE TABLE event_embeddings (
    event_id         UUID PRIMARY KEY REFERENCES events(id),
    tenant_id        UUID         NOT NULL,
    embedding_model  VARCHAR(100) NOT NULL,    -- "text-embedding-3-small" | "voyage-2"
    indexed_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_embeddings_tenant ON event_embeddings(tenant_id, indexed_at DESC);

-- 差集查询用：events LEFT JOIN event_embeddings WHERE event_embeddings.event_id IS NULL
-- 给批量补 index 历史数据用
```

### Event Schema Registry 新增类型（迁移 007）

```sql
-- 007_new_event_schemas.sql

INSERT INTO event_schemas (type, domain, description, payload_schema, entity_roles) VALUES

-- Planning Engine 产生的事件（执行闭环）
('plan.created',
 'workflow', 'Plan 生成完成',
 '{"goal":{"type":"string"},"plan_id":{"type":"string"},"overall_confidence":{"type":"number"}}',
 ARRAY['company','person','project']),

('plan.task.started',
 'workflow', 'Task 开始执行',
 '{"task_id":{"type":"string"},"plan_id":{"type":"string"},"assigned_to":{"type":"string"}}',
 ARRAY[]::TEXT[]),

('plan.task.completed',
 'workflow', 'Task 执行完成',
 '{"task_id":{"type":"string"},"plan_id":{"type":"string"},"result":{"type":"string"},"success":{"type":"boolean"}}',
 ARRAY[]::TEXT[]),

('plan.completed',
 'workflow', 'Plan 全部完成',
 '{"plan_id":{"type":"string"},"completion_rate":{"type":"number"},"completed_tasks":{"type":"integer"}}',
 ARRAY[]::TEXT[]),

-- 系统可观测性事件（可选，不强制）
('system.drift.alert',
 'internal', 'Assessor 漂移告警',
 '{"assessor_version":{"type":"string"},"drift_rate":{"type":"number"},"decision_type":{"type":"string"}}',
 ARRAY[]::TEXT[]);
```

---

## 九、API 变更一览

### 新增 API

```
# Planning Engine
POST /plans
  body: {tenant_id, entity_id, goal}
  → {plan_id, status: "generating", estimated_seconds: 30}

GET  /plans/{plan_id}
  → PlanDetail {plan, tasks[], overall_confidence, based_on_context_version}

GET  /plans
  params: tenant_id, entity_id（可选）, status（可选）
  → List[PlanSummary]

PUT  /plans/{plan_id}/activate
  → {plan_id, status: "active"}

PUT  /plans/{plan_id}/abandon
  → {plan_id, status: "abandoned"}

PUT  /tasks/{task_id}/status
  body: {status, result_note（可选）}
  → 自动写入 Pulse Event（type: "plan.task.completed"）+ decision_outcomes
  → TaskDetail

# Evolution Analytics
GET  /analytics/drift-log
  params: tenant_id, assessor_version（可选）, days（默认 30）
  → List[DriftLogEntry {assessor_version, drift_rate, is_alert, period}]

GET  /analytics/model-comparison
  params: tenant_id, decision_type, days（默认 30）
  → List[{assessor_version, total, positive_count, positive_rate, avg_metric_value}]

GET  /analytics/outcome-summary
  params: tenant_id, period（"7d" | "30d" | "90d"）
  → {total_signals, positive_rate, top_decision_types[], drift_alerts[]}

# Semantic Search
GET  /events/semantic-search
  params: q, tenant_id, limit（默认 10）, domain（可选）, entity_id（可选）
  → List[{event_id, score, event_type, occurred_at, payload_snippet}]

GET  /entities/{id}/similar
  params: tenant_id, limit（默认 5）
  → List[{entity_id, name, type, similarity_score}]

# WebSocket
WS /ws/contexts/{entity_id}?tenant_id=   → Context 状态实时推送
WS /ws/plans/{plan_id}?tenant_id=        → Plan 生成进度实时推送
```

### 变更 API（向后兼容，只新增字段）

```
GET  /contexts/{entity_id}    → 返回体新增 "active_plan_count" 字段
POST /outcomes                → 接受新的 metric_type / metric_value 字段（可选，不填也能工作）
```

### 不变 API（100% 保留）

所有 v0.1/v0.1.1 API 保持不变，v0.2 不 breaking change 任何已有端点。

---

## 十、技术栈变更

| 组件 | v0.1/v0.1.1 | v0.2 | 说明 |
|------|-------------|------|------|
| Graph 框架 | ❌ | **LangGraph 0.1.x（新增）** | Python Pulse 内部使用，外部不感知 |
| 向量数据库 | ❌ | **Qdrant 1.9.x（新增）** | docker-compose 新增服务 |
| Embedding API | ❌ | OpenAI text-embedding-3-small | `.env` 新增 `EMBEDDING_API_KEY` |
| WebSocket | ❌ | FastAPI 原生（激活） | 不引入新依赖，starlette 已有 |
| Prometheus | 预留端点 | **prometheus-client（激活）** | `/metrics` 端点正式启用 |
| LLM 模型 | claude-haiku（Assessment） | + claude-sonnet（Planning Node 1/2/4） | 新增模型配置项，不替换旧配置 |

### docker-compose.yml 新增

```yaml
  qdrant:
    image: qdrant/qdrant:v1.9.0
    ports:
      - "6333:6333"    # REST API
      - "6334:6334"    # gRPC
    volumes:
      - qdrant_data:/qdrant/storage

volumes:
  pgdata:
  qdrant_data:    # 新增
```

### requirements.txt 新增

```
langgraph==0.1.19
qdrant-client==1.9.1
openai==1.35.0              # 用于 Embedding（或换 voyageai==0.2.3）
prometheus-client==0.20.0
apscheduler==3.10.4         # Loop 2 Cron（或复用 RQ scheduler）
```

### .env.example 新增

```
EMBEDDING_API_KEY=sk-...         # OpenAI key（embedding 专用，可与 ANTHROPIC_API_KEY 共存）
QDRANT_URL=http://localhost:6333
QDRANT_API_KEY=                  # 本地开发留空，生产环境填写
PLANNING_MODEL=claude-sonnet-4-6 # Planning Engine 使用的模型
DRIFT_ALERT_THRESHOLD=0.30       # Loop 2 漂移告警阈值（可按租户覆盖）
```

---

## 十一、v0.2 边界定义（Out of Scope）

| 不做的事 | 原因 |
|---------|------|
| Agent Skill 体系 | 用户明确"skill不着急"，等 Planning Engine 跑出真实数据后再设计 |
| Plan 规则自动触发 | 需要先积累手动触发的数据和规律，v0.3 再做 |
| 嵌套 / 并行 Plan 步骤（DAG） | 先跑通线性 step，用真实数据倒推是否需要 |
| SalesAgent 的完整 Planning 集成 | v0.2 Pulse 侧完成 API，SalesAgent 调用侧是独立工作，不在本 PRD 范围 |
| 外部 Agent 开放接入（第三方应用） | REST API 已预留，v0.3 正式开放文档和鉴权 |
| Qdrant 高可用（Cluster 模式） | 开发阶段单节点，生产再评估 |
| Plan 模板库 / Marketplace | 没有足够的真实 Plan 数据，无法提炼模板 |
| Billing / 用量计费 | 没有收费需求 |
| 把 SalesAgent 改为完整事件溯源 | v0.1.1 已明确不做，继续不做 |
| 多租户管理 UI（Tenant CRUD） | 手动配置够用 |
| Context 语义搜索（`pulse_contexts` Collection） | 先做 `pulse_events`，Context 语义搜索需求确认后再开 |

---

## 十二、实施顺序与里程碑

### 依赖关系图

```
Migration 004-007（数据地基）
    ↓ 完成后以下三轨并行
┌────────────┬────────────────┬───────────────┐
│ 轨道 A      │ 轨道 B         │ 轨道 C         │
│ Planning    │ Evolution      │ Semantic       │
│ Engine      │ Loop           │ 智能           │
└────────────┴────────────────┴───────────────┘
    ↓
M5 Planning LangGraph（依赖 M4 数据层）
    ↓
M6 执行闭环（依赖 M5）
    ↓
M7 Dashboard 全量更新（依赖所有前置 M）
```

### 里程碑表

| 里程碑 | 内容 | 产出 | 估计工作量 |
|--------|------|------|-----------|
| **M1 基础设施** | Migration 004-007 + Qdrant docker-compose + RLS 开启 | 全部新表就绪，Qdrant 可写入，RLS 无法绕过 | 1 天 |
| **M2 Evolution Loop** | Loop 2 Cron（漂移检测）+ Loop 3 对比 API + decision_outcomes metric 列激活 | Loop 2/3 数据可查，告警条件可触发 | 1.5 天 |
| **M3 Semantic Pipeline** | Embed Worker + event_embeddings tracking + 语义搜索 API | 新 Event 自动 index，`/events/semantic-search` 可用 | 1.5 天 |
| **M4 Planning 数据层** | plans / plan_tasks 表 + 基础 CRUD API（不含 LangGraph，暂时返回空 Plan） | `POST /plans` 可接受请求，tasks 可手动填写和更新 | 1 天 |
| **M5 Planning LangGraph** | LangGraph 4 步推理链 + RQ 异步任务 + WebSocket 进度推送 | Plan 自动生成，4 个 Node 可观测，推理链可追踪 | 2.5 天 |
| **M6 执行闭环** | Task 状态更新 → Pulse Event 写回 → Context stale → decision_outcomes metric 写入 | Planning Engine 输出质量被量化，Loop 1/2 信号覆盖 Plan 质量 | 1 天 |
| **M7 Dashboard 更新** | 漂移告警面板 + 模型对比面板 + Plan 管理 UI + 语义搜索 UI + 轮询→WebSocket 切换 | v0.2 全部功能可交互 | 2 天 |

**总估计工作量**：约 10-11 天

### 验收清单（v0.2 完整）

```
Planning Engine
[ ] POST /plans 提交一个 Goal → 30s 内返回包含 tasks 的 Plan（status: draft）
[ ] LangGraph 的 4 个 Node 均有结构化日志输出（node 名 + 耗时）
[ ] 同一 Entity 同时提交两个 Plan 请求，两个 Plan 独立生成，不互相干扰
[ ] PUT /tasks/{id}/status 执行后，Pulse events 表有对应的 plan.task.completed 记录
[ ] Task 执行后，对应 Entity 的 Context 状态变为 stale

Evolution Loop
[ ] 每日 Cron 运行后，assessor_drift_log 有新记录
[ ] 手动向 decision_outcomes 插入超阈值的 negative 信号，下次 Cron 后 is_alert = TRUE
[ ] GET /analytics/model-comparison 按 assessor_version 正确分组返回 positive_rate
[ ] POST /outcomes 新增带 metric_type + metric_value 的请求，字段正确写入

Semantic Intelligence
[ ] 摄入一个新 Event 后，10s 内 event_embeddings 表有对应记录
[ ] GET /events/semantic-search?q=XXX 返回语义相关结果（score > 0）
[ ] 不同 tenant_id 的语义搜索结果完全隔离

Infrastructure
[ ] 手动绕过应用层 tenant_id，直接 psql 查询返回空（RLS 生效）
[ ] WS /ws/contexts/{id} 连接后，触发 Context 重建，WebSocket 收到 context.fresh 消息
[ ] GET /metrics 返回 Prometheus 格式数据，pulse_events_ingested_total 计数正确
```

---

## 附录：v0.2 完成后 Pulse OS 能力全景

| 能力维度 | v0.1 | v0.2 |
|---------|------|------|
| 事件摄入与规范化 | ✅ 结构化 | ✅ 结构化 + 向量索引 |
| 实体识别与 Context 生成 | ✅ 精确匹配 | ✅ + 语义辅助去重 |
| Context 质量评估 | ✅ label 信号 | ✅ + metric 量化 |
| Assessor 质量监控 | ❌ | ✅ 漂移检测 + A/B 对比 |
| 语义查询 | ❌ | ✅ Qdrant 向量搜索 |
| 决策规划 | ❌ | ✅ LangGraph 4 步推理 Plan |
| 执行反馈闭环 | 部分（Loop 1） | ✅ 完整（Loop 1/2/3） |
| 多租户隔离 | 应用层 | 应用层 + DB RLS（双保险） |
| 实时推送 | 轮询 | WebSocket |
| 可观测性 | /health | /health + /metrics（Prometheus） |

---

*Pulse OS v0.2 PRD — Planning Engine · Evolution Loop · 语义智能*  
*"From information to action, from action to evolution."*
