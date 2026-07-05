# Pulse OS — Claude Code 执行技术规格
## v0.1 Information Context Engine + v0.1.1 Integration Patch

> 这份文档是给 Claude Code 的直接执行规格，不是设计讨论文档。
> 每一节都包含：做什么、不做什么、验收标准。按顺序执行，不要跳跃。

---

## 0. 项目结构

```
pulse-os/
├── docker-compose.yml
├── .env.example
├── alembic/                    # 数据库迁移
│   ├── env.py
│   └── versions/
├── pulse/                      # Python FastAPI 服务
│   ├── main.py
│   ├── config.py
│   ├── db.py                   # SQLAlchemy engine + session
│   ├── models/                 # SQLAlchemy ORM models
│   │   ├── raw_event.py
│   │   ├── event.py
│   │   ├── entity.py
│   │   ├── assessment.py
│   │   ├── context.py
│   │   ├── entity_context_index.py
│   │   ├── event_schema.py
│   │   ├── workflow_run.py     # v0.1.1
│   │   └── decision_outcome.py # v0.1.1
│   ├── routers/
│   │   ├── ingest.py           # POST /webhook/:source
│   │   ├── entities.py
│   │   ├── contexts.py
│   │   └── health.py
│   ├── services/
│   │   ├── normalizer.py       # Source → Fact
│   │   ├── assessment_engine.py
│   │   ├── context_compiler.py
│   │   ├── entity_index.py     # stale 机制
│   │   └── workflow_projector.py  # v0.1.1
│   ├── workers/
│   │   └── rq_worker.py
│   └── schemas/                # Pydantic schemas (API I/O)
│       ├── event.py
│       ├── context.py
│       └── outcome.py
└── frontend/                   # Next.js 14
    ├── package.json
    └── app/
        ├── page.tsx            # Entity 列表
        ├── entities/[id]/
        │   └── page.tsx        # Context 查看 + 手动重建
        └── api/                # Next.js API routes → Pulse REST
```

---

## 1. 环境与基础设施

### docker-compose.yml

```yaml
version: "3.9"
services:
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: pulse
      POSTGRES_USER: pulse
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data
    command: >
      postgres
        -c wal_level=logical
        -c max_replication_slots=4
        -c max_wal_senders=4

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

  api:
    build: ./pulse
    env_file: .env
    ports:
      - "8000:8000"
    depends_on:
      - postgres
      - redis
    command: uvicorn pulse.main:app --host 0.0.0.0 --port 8000 --reload

  worker:
    build: ./pulse
    env_file: .env
    depends_on:
      - postgres
      - redis
    command: rq worker --url ${REDIS_URL} pulse-default

volumes:
  pgdata:
```

### .env.example

```
POSTGRES_URL=postgresql+asyncpg://pulse:changeme@localhost:5432/pulse
REDIS_URL=redis://localhost:6379/0
OPENAI_API_KEY=sk-...          # 或 ANTHROPIC_API_KEY，视 assessment engine 使用哪个
PULSE_DEFAULT_TENANT_ID=00000000-0000-0000-0000-000000000000
```

### pulse/requirements.txt

```
fastapi==0.111.0
uvicorn[standard]==0.30.0
sqlalchemy[asyncio]==2.0.30
asyncpg==0.29.0
alembic==1.13.1
pydantic==2.7.1
pydantic-settings==2.2.1
rq==1.16.2
redis==5.0.4
httpx==0.27.0
anthropic==0.28.0            # 用于 Assessment AI
python-dotenv==1.0.1
```

---

## 2. 数据库 Schema（迁移顺序严格执行）

### 迁移 001：核心表（v0.1）

```sql
-- 迁移 001_create_core_tables.sql

-- tenant_id 从第一张表起就是顶层列，不是 JSONB 内字段
-- v0.1 阶段所有数据写入 PULSE_DEFAULT_TENANT_ID

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE raw_events (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID         NOT NULL,
    source_type VARCHAR(50)  NOT NULL,
    source_id   VARCHAR(255),
    raw_payload JSONB        NOT NULL,
    received_at TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_raw_events_tenant ON raw_events(tenant_id, received_at DESC);
CREATE UNIQUE INDEX idx_raw_events_dedup ON raw_events(tenant_id, source_type, source_id)
    WHERE source_id IS NOT NULL;

CREATE TABLE events (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id      UUID         NOT NULL,
    schema_version INTEGER      NOT NULL DEFAULT 1,
    occurred_at    TIMESTAMPTZ  NOT NULL,
    ingested_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    source_type    VARCHAR(50)  NOT NULL,
    source_id      VARCHAR(255),
    raw_event_id   UUID         REFERENCES raw_events(id),
    type           VARCHAR(100) NOT NULL,
    domain         VARCHAR(50)  NOT NULL,
    entities       JSONB        NOT NULL DEFAULT '[]',
    payload        JSONB        NOT NULL,
    metadata       JSONB        NOT NULL DEFAULT '{}'
);
CREATE INDEX idx_events_tenant_occurred   ON events(tenant_id, occurred_at DESC);
CREATE INDEX idx_events_tenant_type       ON events(tenant_id, type);
CREATE INDEX idx_events_entities          ON events USING GIN(entities);

CREATE TABLE entities (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id  UUID         NOT NULL,
    type       VARCHAR(50)  NOT NULL,
    name       VARCHAR(255) NOT NULL,
    aliases    TEXT[]       DEFAULT '{}',
    attributes JSONB        NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_entities_tenant_type  ON entities(tenant_id, type);
CREATE INDEX idx_entities_aliases      ON entities USING GIN(aliases);

CREATE TABLE assessments (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id        UUID         NOT NULL,
    event_id         UUID         NOT NULL REFERENCES events(id),
    assessor_type    VARCHAR(20)  NOT NULL CHECK (assessor_type IN ('system','rule','ai','human')),
    assessor_id      VARCHAR(255) NOT NULL,
    assessor_version VARCHAR(50)  NOT NULL,   -- 必填，不允许空
    assessment_type  VARCHAR(50)  NOT NULL,
    score            NUMERIC(4,3) NOT NULL CHECK (score >= 0 AND score <= 1),
    reason           TEXT,
    assessed_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_assessments_tenant_event   ON assessments(tenant_id, event_id);
CREATE INDEX idx_assessments_type_assessor  ON assessments(assessment_type, assessor_type, assessed_at DESC);

CREATE TABLE event_schemas (
    type           VARCHAR(100) PRIMARY KEY,   -- 全局共享，无 tenant_id
    domain         VARCHAR(50)  NOT NULL,
    version        VARCHAR(20)  NOT NULL DEFAULT '1.0.0',
    description    TEXT,
    payload_schema JSONB        NOT NULL DEFAULT '{}',
    entity_roles   TEXT[]       DEFAULT '{}',
    deprecated     BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE TABLE entity_context_index (
    tenant_id  UUID        NOT NULL,
    entity_id  UUID        NOT NULL REFERENCES entities(id),
    context_id UUID        NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (tenant_id, entity_id, context_id)
);

CREATE TABLE contexts (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               UUID         NOT NULL,
    anchor_type             VARCHAR(20)  NOT NULL CHECK (anchor_type IN ('entity','topic')),
    anchor_id               UUID         NOT NULL,
    status                  VARCHAR(20)  NOT NULL DEFAULT 'fresh'
                                         CHECK (status IN ('fresh','stale','rebuilding','archived')),
    summary                 TEXT,
    key_entities            JSONB        NOT NULL DEFAULT '[]',
    timeline                JSONB        NOT NULL DEFAULT '[]',
    based_on_event_ids      UUID[]       DEFAULT '{}',
    based_on_assessment_ids UUID[]       DEFAULT '{}',
    generated_at            TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    valid_until             TIMESTAMPTZ,
    version                 INTEGER      NOT NULL DEFAULT 1
);
CREATE INDEX idx_contexts_tenant_anchor  ON contexts(tenant_id, anchor_type, anchor_id);
CREATE INDEX idx_contexts_status         ON contexts(status);
-- 每个 tenant 内同一 anchor 最多一个活跃 Context
CREATE UNIQUE INDEX idx_contexts_anchor_active
    ON contexts(tenant_id, anchor_type, anchor_id) WHERE status != 'archived';
```

### 迁移 002：v0.1.1 补充表

```sql
-- 迁移 002_add_v011_tables.sql

-- Workflow 投影表（来自 v0.1.1 PRD 变更三）
CREATE TABLE workflow_runs (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id      UUID         NOT NULL,
    workflow_type  VARCHAR(100) NOT NULL,
    processor_id   VARCHAR(50)  NOT NULL,
    external_ref_id VARCHAR(255),
    status         VARCHAR(20)  NOT NULL DEFAULT 'running'
                   CHECK (status IN ('running','completed','failed','abandoned')),
    started_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    ended_at       TIMESTAMPTZ,
    outcome        JSONB        DEFAULT '{}',
    based_on_event_ids UUID[]   DEFAULT '{}'
);
CREATE INDEX idx_workflow_runs_tenant    ON workflow_runs(tenant_id, workflow_type, status);
CREATE INDEX idx_workflow_runs_extref    ON workflow_runs(processor_id, external_ref_id);

CREATE TABLE workflow_steps (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workflow_run_id UUID         NOT NULL REFERENCES workflow_runs(id),
    step_name       VARCHAR(100) NOT NULL,
    step_order      INTEGER      NOT NULL,
    status          VARCHAR(20)  NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending','running','completed','failed','skipped')),
    started_at      TIMESTAMPTZ,
    ended_at        TIMESTAMPTZ,
    event_id        UUID
);
CREATE INDEX idx_workflow_steps_run ON workflow_steps(workflow_run_id, step_order);

-- Outcome 信号表（Evolution Loop 地基，label 版本）
-- v0.2 扩展时加 metric_type + metric_value 两列，不改现有列
CREATE TABLE decision_outcomes (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID         NOT NULL,
    context_id      UUID         NOT NULL REFERENCES contexts(id),
    context_version INTEGER      NOT NULL,
    assessor_version VARCHAR(50),            -- 从关联 Assessment 取，用于 Loop 3 A/B 对比
    decision_type   VARCHAR(100) NOT NULL,   -- "lead.qualify" | "reply.approve" | ...
    outcome_signal  VARCHAR(20)  NOT NULL
                    CHECK (outcome_signal IN ('positive','negative','neutral','pending')),
    outcome_detail  JSONB        DEFAULT '{}',
    signaled_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    signal_source   VARCHAR(20)  NOT NULL
                    CHECK (signal_source IN ('human','system','rule'))
);
CREATE INDEX idx_outcomes_context      ON decision_outcomes(context_id);
CREATE INDEX idx_outcomes_tenant_type  ON decision_outcomes(tenant_id, decision_type, signaled_at DESC);
CREATE INDEX idx_outcomes_assessor_ver ON decision_outcomes(assessor_version, outcome_signal);
```

### Event Schema Registry 初始数据

```sql
-- 迁移 003_seed_event_schemas.sql

INSERT INTO event_schemas (type, domain, description, payload_schema, entity_roles) VALUES
-- GitHub
('github.pr.merged',   'engineering', 'PR 合并', '{"pr_number":{"type":"integer"},"repo":{"type":"string"},"author":{"type":"string"}}', ARRAY['person','project']),
('github.pr.opened',   'engineering', 'PR 开启', '{"pr_number":{"type":"integer"},"repo":{"type":"string"}}', ARRAY['person','project']),
('github.issue.closed','engineering', 'Issue 关闭', '{"issue_number":{"type":"integer"},"repo":{"type":"string"}}', ARRAY['person','project']),

-- News RSS
('news.article.published', 'market', '新闻发布', '{"title":{"type":"string"},"url":{"type":"string"},"source":{"type":"string"}}', ARRAY['company','topic','technology']),

-- Manual Input
('manual.note.created', 'internal', '人工记录', '{"content":{"type":"string"}}', ARRAY['company','person','topic']),

-- SalesAgent (v0.1.1)
('sales.lead.created',               'sales',    'Lead 创建',          '{"source":{"type":"string"},"company":{"type":"string"}}',          ARRAY['person']),
('sales.lead.stage_changed',         'sales',    'Lead 阶段变化',       '{"from_stage":{"type":"string"},"to_stage":{"type":"string"}}',     ARRAY['person']),
('sales.conversation.status_changed','sales',    '对话状态变化',        '{"from_status":{"type":"string"},"to_status":{"type":"string"},"channel":{"type":"string"}}', ARRAY['person','topic']),
('sales.ai.call_completed',          'internal', 'AI 调用完成',         '{"jobType":{"type":"string"},"success":{"type":"boolean"},"estimatedCostUSD":{"type":"number"}}', ARRAY[]::TEXT[]),
('sales.workflow.started',           'workflow', 'Workflow 启动',       '{"workflow_type":{"type":"string"},"external_ref_id":{"type":"string"}}', ARRAY[]::TEXT[]),
('sales.workflow.step_completed',    'workflow', 'Workflow 步骤完成',   '{"workflow_run_ref":{"type":"string"},"step_name":{"type":"string"},"step_order":{"type":"integer"},"status":{"type":"string"}}', ARRAY[]::TEXT[]),
('sales.workflow.completed',         'workflow', 'Workflow 完成',       '{"workflow_run_ref":{"type":"string"},"final_status":{"type":"string"},"outcome":{"type":"object"}}', ARRAY[]::TEXT[]);
```

---

## 3. 核心服务实现规格

### 3.1 Event Ingestion（routers/ingest.py）

**接口**：`POST /webhook/{source_type}`

**请求体**：

```python
class IngestRequest(BaseModel):
    tenant_id: UUID = Field(default_factory=lambda: UUID(settings.DEFAULT_TENANT_ID))
    source_id: Optional[str] = None      # Source 侧 ID，用于去重
    occurred_at: datetime
    type: str                             # 必须在 event_schemas 中注册
    payload: dict

class IngestResponse(BaseModel):
    raw_event_id: UUID
    event_id: Optional[UUID]             # None 表示被去重跳过
    status: Literal["created", "duplicate"]
```

**处理流程**（同步部分，必须在一个数据库事务内完成）：

```
1. 写入 raw_events（带去重：ON CONFLICT ON (tenant_id, source_type, source_id) DO NOTHING）
2. 验证 type 在 event_schemas 中存在且未 deprecated
3. 规范化 payload（调用对应 source 的 Normalizer）
4. 写入 events（同一事务）
5. 触发 Entity Index 更新（异步，事务提交后入 RQ 队列）
6. 触发 Assessment 生成（异步，入 RQ 队列）
7. 返回 202
```

**不做**：不在 HTTP 请求内做 AI 调用，不做同步 Context 重建。

### 3.2 Context 查询（routers/contexts.py）

**接口**：`GET /contexts/{entity_id}`

**关键行为**（这是 v0.1 地雷1的修复）：

```python
async def get_context(entity_id: UUID, tenant_id: UUID):
    context = await db.get_active_context(tenant_id, "entity", entity_id)

    if context is None:
        # 首次请求：立即返回，异步触发构建
        await enqueue_context_rebuild(tenant_id, entity_id, priority="high")
        return ContextResponse(status="building", context=None, eta_seconds=30)

    if context.status == "stale":
        # 已有旧版本：立即返回旧数据，异步触发重建
        await enqueue_context_rebuild(tenant_id, entity_id, priority="normal")
        return ContextResponse(status="stale", context=context.to_dict())

    return ContextResponse(status=context.status, context=context.to_dict())
```

**响应体**：

```python
class ContextResponse(BaseModel):
    status: Literal["fresh", "stale", "rebuilding", "building"]
    context: Optional[ContextDetail]
    eta_seconds: Optional[int] = None    # building 状态时给出预估
```

**不做**：不做 WebSocket 推送（v0.1 前端轮询即可），不做同步等待。

### 3.3 Context 重建（services/context_compiler.py）

**并发锁（这是 v0.1 地雷2的修复）**：

```python
import redis
from uuid import UUID

REBUILD_LOCK_TTL = 90  # 秒，够跑完 AI 摘要

async def rebuild_context(tenant_id: UUID, entity_id: UUID):
    lock_key = f"rebuild_lock:{tenant_id}:{entity_id}"
    redis_client = get_redis()

    # SET NX EX：只有第一个 Worker 能拿到锁
    acquired = redis_client.set(lock_key, "1", nx=True, ex=REBUILD_LOCK_TTL)
    if not acquired:
        # 已有重建在跑，跳过（不是错误）
        return

    try:
        await _do_rebuild(tenant_id, entity_id)
    finally:
        redis_client.delete(lock_key)

async def _do_rebuild(tenant_id: UUID, entity_id: UUID):
    # 1. 把当前 context 标记为 rebuilding
    await db.update_context_status(tenant_id, entity_id, "rebuilding")

    # 2. 拉取关联的 Events（最近 90 天，最多 100 条）
    events = await db.get_entity_events(tenant_id, entity_id, limit=100, days=90)

    # 3. 拉取每个 Event 最权威的 Assessment
    #    优先级：human > rule > ai > system，同类取最新
    assessments = await db.get_best_assessments(tenant_id, [e.id for e in events])

    # 4. 过滤低质量 Event（business_relevance < 0.3 的跳过）
    relevant_events = [
        e for e in events
        if assessments.get(e.id, {}).get("business_relevance", 1.0) >= 0.3
    ]

    # 5. 调用 AI 生成摘要（model: claude-haiku 或 gpt-4o-mini，控制成本）
    summary, timeline, key_entities = await ai_summarize(relevant_events, assessments)

    # 6. 写入新 Context（version +1，旧 Context 标记 archived）
    old_context = await db.get_active_context(tenant_id, "entity", entity_id)
    new_version = (old_context.version + 1) if old_context else 1

    if old_context:
        await db.update_context_status_by_id(old_context.id, "archived")

    await db.create_context(
        tenant_id=tenant_id,
        anchor_type="entity",
        anchor_id=entity_id,
        status="fresh",
        summary=summary,
        timeline=timeline,
        key_entities=key_entities,
        based_on_event_ids=[e.id for e in relevant_events],
        based_on_assessment_ids=list(assessments.keys()),
        version=new_version,
    )
```

**AI 摘要 Prompt 结构**：

```
你是一个企业信息分析助手。根据以下关于实体 {entity_name} 的事件列表，
生成一份简洁的上下文摘要，用于辅助业务决策。

要求：
- summary：3-5 句话，说明当前状态和关键趋势
- timeline：最多 10 个时间节点，格式 [{date, event_type, description}]
- key_entities：与此实体关联最密切的其他实体列表，最多 5 个

事件列表（按时间倒序）：
{events_json}

以 JSON 格式输出，不要包含其他内容。
```

### 3.4 Entity Index & Stale 机制（services/entity_index.py）

**触发点**：每次 Event 写入后，异步执行以下逻辑：

```python
async def on_event_ingested(tenant_id: UUID, event_id: UUID):
    event = await db.get_event(event_id)

    for entity_ref in event.entities:
        entity_id = entity_ref["id"]

        # 1. 更新 entity_context_index
        await db.upsert_entity_context_index(tenant_id, entity_id)

        # 2. 把该 Entity 的活跃 Context 标记为 stale
        await db.mark_context_stale(tenant_id, "entity", entity_id)
        # mark_context_stale 实现：
        # UPDATE contexts SET status = 'stale'
        # WHERE tenant_id = $1 AND anchor_type = 'entity' AND anchor_id = $2
        # AND status = 'fresh'
```

**不做**：不在 stale 触发时立即重建，等用户请求时再懒重建（见 3.2）。

### 3.5 Assessment Engine（services/assessment_engine.py）

**触发点**：Event 写入后，RQ 异步执行。

**评估流程（按类型顺序）**：

```python
async def run_assessments(tenant_id: UUID, event_id: UUID):
    event = await db.get_event(event_id)

    # 1. system：来源可信度（同步，规则）
    source_score = SOURCE_RELIABILITY_MAP.get(event.source_type, 0.5)
    await write_assessment(tenant_id, event_id,
        assessor_type="system",
        assessor_id="source_reliability_v1",
        assessor_version="1.0.0",
        assessment_type="source_reliability",
        score=source_score,
    )

    # 2. ai：业务相关性（异步，AI 调用）
    relevance_score, reason = await ai_score_relevance(event)
    await write_assessment(tenant_id, event_id,
        assessor_type="ai",
        assessor_id="claude-haiku-20240307",
        assessor_version="claude-haiku-20240307",   # 用模型版本号
        assessment_type="business_relevance",
        score=relevance_score,
        reason=reason,
    )

# 来源可信度预设值
SOURCE_RELIABILITY_MAP = {
    "github": 0.95,
    "news_rss": 0.70,
    "manual_input": 0.85,
    "webhook": 0.80,
    "salesagent": 0.90,
    "internal": 0.95,
}
```

**批量写入要求**：

```python
# Worker 消费 RQ 任务时，默认批量大小 20
# 不要 for event in batch: await write_assessment(event)
# 要用批量 INSERT：
async def batch_write_assessments(records: list[AssessmentCreate]):
    await db.execute(
        insert(Assessment).values([r.dict() for r in records])
    )
```

### 3.6 Workflow Projector（services/workflow_projector.py）— v0.1.1

**触发点**：Event type 匹配 `*.workflow.*` 时，异步执行。

```python
async def on_workflow_event(tenant_id: UUID, event: Event):
    payload = event.payload

    if event.type.endswith(".workflow.started"):
        await db.execute(insert(WorkflowRun).values(
            tenant_id=tenant_id,
            workflow_type=payload["workflow_type"],
            processor_id=event.source_type,
            external_ref_id=payload["external_ref_id"],
            status="running",
            based_on_event_ids=[event.id],
        ))

    elif event.type.endswith(".workflow.step_completed"):
        run = await db.get_workflow_run(tenant_id, event.source_type, payload["workflow_run_ref"])
        if run:
            await db.upsert_workflow_step(
                workflow_run_id=run.id,
                step_name=payload["step_name"],
                step_order=payload["step_order"],
                status=payload["status"],
                event_id=event.id,
            )

    elif event.type.endswith(".workflow.completed"):
        run = await db.get_workflow_run(tenant_id, event.source_type, payload["workflow_run_ref"])
        if run:
            await db.update(WorkflowRun,
                id=run.id,
                status=payload["final_status"],
                ended_at=datetime.utcnow(),
                outcome=payload.get("outcome", {}),
            )
```

**幂等保证**：`get_workflow_run` 通过 `(processor_id, external_ref_id)` 唯一定位，重复投影不产生重复记录。

---

## 4. API 完整列表

```
# Health
GET  /health                          → {status: "ok", db: "ok", redis: "ok"}

# Ingestion
POST /webhook/{source_type}           → IngestResponse

# Entities
GET  /entities                        → List[EntitySummary]  (带 tenant_id 过滤)
GET  /entities/{id}                   → EntityDetail
POST /entities                        → EntityDetail         (手动创建)

# Contexts
GET  /contexts/{entity_id}            → ContextResponse      (含冷启动逻辑)
POST /contexts/{entity_id}/rebuild    → {job_id, status: "queued"}  (手动触发)

# Outcomes (v0.1.1)
POST /outcomes                        → OutcomeCreated
GET  /outcomes?context_id=&decision_type=  → List[Outcome]

# Workflow (v0.1.1, 只读 API)
GET  /workflows?tenant_id=&workflow_type=&status=  → List[WorkflowRunSummary]
GET  /workflows/{run_id}              → WorkflowRunDetail

# Schema Registry (只读)
GET  /schemas                         → List[EventSchema]
GET  /schemas/{type}                  → EventSchema
```

---

## 5. SalesAgent 侧变更（v0.1.1）

### 5.1 新增 event_outbox 表（Supabase 执行）

```sql
CREATE TABLE event_outbox (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id      UUID         NOT NULL,
    event_type     VARCHAR(100) NOT NULL,
    entities       JSONB        NOT NULL DEFAULT '[]',
    payload        JSONB        NOT NULL,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    relayed_at     TIMESTAMPTZ,
    relay_attempts INTEGER      NOT NULL DEFAULT 0
);
CREATE INDEX idx_outbox_pending ON event_outbox(created_at) WHERE relayed_at IS NULL;
```

### 5.2 Outbox 写入规则

在以下操作的 **同一数据库事务** 内追加 outbox 记录：

| 触发操作 | outbox event_type | entities |
|---------|------------------|----------|
| `Lead.stage` UPDATE | `sales.lead.stage_changed` | `[{type:"person", id:leadId, role:"subject"}]` |
| `Lead` INSERT | `sales.lead.created` | `[{type:"person", id:leadId, role:"subject"}]` |
| `Conversation.status` UPDATE | `sales.conversation.status_changed` | `[{type:"person", id:leadId}, {type:"topic", id:conversationId}]` |
| Campaign 启动 | `sales.workflow.started` | `[]` |
| CampaignRun 步骤完成 | `sales.workflow.step_completed` | `[]` |
| Campaign 结束 | `sales.workflow.completed` | `[]` |

**Prisma 事务写法**：

```typescript
// 以 Lead stage 变更为例
await prisma.$transaction([
  prisma.lead.update({
    where: { id: leadId },
    data: { stage: newStage },
  }),
  prisma.leadActivity.create({
    data: { leadId, type: "stage_changed", metadata: { from: oldStage, to: newStage } },
  }),
  prisma.eventOutbox.create({
    data: {
      tenantId: organizationId,
      eventType: "sales.lead.stage_changed",
      entities: [{ type: "person", id: leadId, role: "subject" }],
      payload: { from_stage: oldStage, to_stage: newStage },
    },
  }),
]);
```

### 5.3 Relay Worker（BullMQ 新队列）

```typescript
// worker/outboxRelay.ts
// 每 10 秒轮询一次，批量取 50 条未发送记录

const PULSE_INGEST_URL = process.env.PULSE_API_URL + "/webhook/salesagent";

async function relayBatch() {
  const pending = await prisma.eventOutbox.findMany({
    where: { relayedAt: null, relayAttempts: { lt: 5 } },
    orderBy: { createdAt: "asc" },
    take: 50,
  });

  for (const record of pending) {
    try {
      const response = await fetch(PULSE_INGEST_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          tenant_id: record.tenantId,
          source_id: record.id,         // outbox.id 作为去重 key
          occurred_at: record.createdAt.toISOString(),
          type: record.eventType,
          payload: record.payload,
          entities: record.entities,
        }),
      });

      if (response.ok || response.status === 409) {
        // 409 = 重复，也算成功
        await prisma.eventOutbox.update({
          where: { id: record.id },
          data: { relayedAt: new Date() },
        });
      } else {
        throw new Error(`HTTP ${response.status}`);
      }
    } catch (err) {
      await prisma.eventOutbox.update({
        where: { id: record.id },
        data: { relayAttempts: { increment: 1 } },
      });
      // relay_attempts >= 5 时 Sentry 告警（接入现有 Sentry）
      if (record.relayAttempts + 1 >= 5) {
        Sentry.captureException(err, { extra: { outboxId: record.id } });
      }
    }
  }
}

// BullMQ repeatable job，每 10 秒
const relayQueue = new Queue("outbox-relay");
relayQueue.add("relay", {}, { repeat: { every: 10_000 } });
```

---

## 6. 非功能要求

### 6.1 必须遵守的不变量

| 规则 | 具体实现 |
|------|---------|
| tenant_id 必须是函数第一参数 | 所有 db.py 函数签名 `async def get_*(tenant_id: UUID, ...)` |
| 查询必须显式带 WHERE tenant_id | 禁止依赖外键关联过滤租户 |
| assessor_version 必填 | DB NOT NULL 约束 + Pydantic required field |
| Event 写入后禁止 UPDATE | 无 UPDATE events 的代码路径，correction 走追加新 Event |
| Context 重建必须持有 Redis 锁 | enqueue 前不加锁，Worker 内加锁（见 3.3） |

### 6.2 错误处理规范

```python
# Ingestion 接口的错误码
200 → 正常
202 → 已接受，异步处理
409 → 重复事件（source_id 去重命中），不是错误
422 → event type 未在 schema registry 注册
500 → 内部错误，记录结构化日志

# Context 接口
200 + status=building  → 首次请求，正在构建
200 + status=stale     → 返回旧版本，后台重建中
200 + status=fresh     → 正常返回
200 + status=rebuilding → 已有重建任务在跑，返回当前版本（如果有）
```

### 6.3 结构化日志格式

```python
import structlog
log = structlog.get_logger()

# 所有写操作必须记录
log.info("event.ingested",
    tenant_id=str(tenant_id),
    event_id=str(event_id),
    event_type=event.type,
    source_type=event.source_type,
    duration_ms=elapsed,
)

log.warning("context.rebuild.skipped",
    tenant_id=str(tenant_id),
    entity_id=str(entity_id),
    reason="lock_not_acquired",
)
```

### 6.4 健康检查

```python
@router.get("/health")
async def health():
    # 检查 DB 连接
    try:
        await db.execute("SELECT 1")
        db_ok = True
    except:
        db_ok = False

    # 检查 Redis 连接
    try:
        redis.ping()
        redis_ok = True
    except:
        redis_ok = False

    status = "ok" if (db_ok and redis_ok) else "degraded"
    return {"status": status, "db": "ok" if db_ok else "error", "redis": "ok" if redis_ok else "error"}
```

---

## 7. 前端（Next.js 14）最小实现

### 页面列表

| 路由 | 功能 |
|------|------|
| `/` | Entity 列表，按类型过滤，显示 Context status badge |
| `/entities/[id]` | Entity 详情 + Context 摘要 + Event timeline + "手动重建" 按钮 |
| `/entities/[id]` | Context status 轮询（每 5 秒，status=building/rebuilding 时才轮询） |
| `/workflows` | Workflow Runs 列表，显示成功率（v0.1.1） |

### Context 状态轮询逻辑

```typescript
// app/entities/[id]/page.tsx
const [context, setContext] = useState(null);
const [polling, setPolling] = useState(false);

useEffect(() => {
  if (!polling) return;
  const interval = setInterval(async () => {
    const res = await fetch(`/api/contexts/${entityId}`);
    const data = await res.json();
    setContext(data);
    if (data.status === "fresh" || data.status === "stale") {
      setPolling(false);  // 停止轮询
    }
  }, 5000);
  return () => clearInterval(interval);
}, [polling, entityId]);
```

### Outcome 信号 UI（Dashboard 侧 Loop 1）

```typescript
// 在 Context 摘要卡片底部
<div className="flex gap-2 mt-4">
  <button onClick={() => submitOutcome("positive")} className="btn-sm btn-success">
    信息准确
  </button>
  <button onClick={() => submitOutcome("negative")} className="btn-sm btn-danger">
    信息有误
  </button>
  <button onClick={() => submitOutcome("neutral")} className="btn-sm btn-secondary">
    信息过时
  </button>
</div>

async function submitOutcome(signal: "positive" | "negative" | "neutral") {
  await fetch("/api/outcomes", {
    method: "POST",
    body: JSON.stringify({
      context_id: contextId,
      context_version: contextVersion,
      decision_type: "context.review",
      outcome_signal: signal,
      signal_source: "human",
    }),
  });
}
```

---

## 8. 验收清单

### v0.1 验收

- [ ] `docker-compose up` 后所有服务健康
- [ ] `POST /webhook/github` 写入一个 PR 事件，`events` 表有记录
- [ ] 同一 `source_id` 重复发送，返回 409，`events` 表无重复记录
- [ ] `GET /contexts/{entity_id}` 首次请求返回 `status: "building"`，30 秒内变为 `"fresh"`
- [ ] 第二次推送同一 Entity 的新 Event 后，Context 状态变为 `"stale"`，再次 GET 返回旧 Context 同时触发后台重建
- [ ] 并发发送 10 个重建请求，数据库只有 1 条 `status = "fresh"` 的 Context
- [ ] 查询时强制带 `tenant_id`，用两个不同 tenant_id 写入同名实体，互不干扰

### v0.1.1 验收

- [ ] SalesAgent 里把 Lead 从 `new` 推进到 `qualified`，10 秒内 Pulse `events` 表有对应记录
- [ ] 手动杀掉 Relay Worker 后重启，未发送事件全部补发，无重复（`source_id` 去重）
- [ ] 跑一次 Campaign，`workflow_runs` 表有完整生命周期记录
- [ ] Dashboard 点击"信息准确"，`decision_outcomes` 和 `assessments`（human 类型）各新增一条记录
- [ ] 用不同 Organization 重复上述操作，Pulse 侧数据完全隔离

---

## 9. 不做的事（Claude Code 不要实现）

| 禁止实现 | 原因 |
|---------|------|
| WebSocket 推送 Context 更新 | 轮询够用，v0.2 再加 |
| SalesAgent 改造为完整事件溯源 | Outbox 已解决漂移，改造代价过大 |
| LangGraph / LangChain 接入 | v0.2 Planning Engine 才需要，通过 REST API 隔离 |
| `metric_type` / `metric_value` 列 | v0.2 加，现在只要 `outcome_signal` label |
| WorkflowRun 接入 Context Compiler | Dashboard 直接 SQL 聚合，不经过 AI 摘要 |
| Qdrant 向量数据库 | v0.2 引入，v0.1 用 pgvector 或不做语义搜索 |
| PostgreSQL RLS | tenant_id 是真实列后开启成本低，但不是本次验收标准 |
| 嵌套/并行 Workflow 步骤 | 先跑通线性 step，真实数据倒推是否需要 |

---

*Pulse OS v0.1 + v0.1.1 — Claude Code Technical Spec*
*"Build the foundation. Close the loop. Ship."*
