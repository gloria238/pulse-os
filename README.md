# Pulse OS

**v0.1 + v0.1.1** — Information Context Engine

实时事件摄取 → AI 评估 → 实体上下文摘要的多源信息聚合引擎。接收 GitHub/News/手动/SalesAgent 的 webhook 事件，自动规范化、打分、编译为可决策的上下文卡片。

## 技术栈

| 层 | 技术 |
|---|---|
| API | FastAPI 0.111 + Uvicorn 0.30 |
| ORM | SQLAlchemy 2.0 (async) + Alembic |
| 数据库 | PostgreSQL 16 |
| 消息队列 | RQ 1.16 + Redis 7 |
| AI | DeepSeek Chat (openai SDK, `deepseek-v4-flash`) |
| 前端 | Next.js 14 App Router + Tailwind |

## 快速开始

### 前置条件

- Node.js ≥ 18
- Python ≥ 3.12
- Podman（或 Docker Desktop，`docker-compose` 兼容）

### 1. 安装 Podman（Windows）

```powershell
winget install RedHat.Podman
podman machine init --memory 4096 --cpus 2 --disk-size 20
podman machine start
```

> 资源限制：Podman VM 4GB + 容器 ~600MB，总计约 5GB，16GB 设备可流畅运行。

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY
```

必填字段：
```
POSTGRES_URL=postgresql+asyncpg://pulse:changeme@localhost:5432/pulse
POSTGRES_PASSWORD=changeme
REDIS_URL=redis://localhost:6379/0
DEEPSEEK_API_KEY=sk-your-key
```

### 3. 启动后端

```bash
podman-compose up -d
```

启动 4 个服务：PostgreSQL 16、Redis 7、FastAPI API、RQ Worker。

### 4. 跑数据库迁移

```bash
podman-compose exec api alembic upgrade head
```

### 5. 验证

```bash
# 健康检查
curl http://localhost:8000/health

# 写入一个 GitHub PR 事件
curl -X POST http://localhost:8000/webhook/github \
  -H "Content-Type: application/json" \
  -d '{
    "occurred_at": "2026-07-06T10:00:00Z",
    "type": "github.pr.merged",
    "payload": {"pr_number": 42, "repo": "demo/repo", "author": "alice"},
    "entities": [{"id": "00000000-0000-0000-0000-000000000001", "type": "person", "name": "alice"}]
  }'

# 查看创建的 Entity
curl "http://localhost:8000/entities"
```

### 6. 启动前端

```bash
cd frontend
npm install
npm run dev        # → http://localhost:3000
```

## API 概览

```
# Health
GET  /health

# Ingestion
POST /webhook/{source_type}          # source_type: github | news_rss | manual_input | salesagent | webhook

# Entities
GET  /entities?type=&tenant_id=
GET  /entities/{id}
POST /entities

# Contexts
GET  /contexts/{entity_id}           # 冷启动："building" → 后台构建 → "fresh"
POST /contexts/{entity_id}/rebuild   # 手动触发重建

# Outcomes (v0.1.1)
POST /outcomes                        # 人工/系统反馈信号
GET  /outcomes?context_id=&decision_type=

# Workflows (v0.1.1)
GET  /workflows?workflow_type=&status=
GET  /workflows/{run_id}

# Schema Registry
GET  /schemas
GET  /schemas/{type}
```

## 核心机制

### Event → Context 数据流

```
POST /webhook/github
  ├─ raw_events（去重：source_id）
  ├─ events（规范化 + schema 校验）
  └─ [异步 RQ]
      ├─ assessments（system 规则 + AI DeepSeek）
      ├─ entity_index（更新索引 + 标记 stale）
      └─ context rebuild（Redis 锁 + AI 摘要）
```

### Context 状态机

| 状态 | 含义 | GET 行为 |
|------|------|---------|
| `building` | 首次请求，后台构建中 | 返回 status + eta_seconds |
| `fresh` | 当前可用 | 返回完整 context |
| `stale` | 有更新事件 | 返回旧 version + 触发后台重建 |
| `rebuilding` | 重建进行中 | 返回当前 version（若有） |
| `archived` | 已被新版本替代 | 不返回 |

### 并发控制

Context 重建持有 Redis 锁（`SET NX EX 90s`），保证同一个 Entity 同时只有 1 个 Worker 在执行重建。

## 租户隔离

所有表第一列 `tenant_id`，所有查询必须显式 `WHERE tenant_id = $1`。v0.1 阶段使用默认租户 `00000000-0000-0000-0000-000000000000`。

## 项目结构

```
pulse-os/
├── docker-compose.yml
├── .env.example / .env
├── alembic/                     # 数据库迁移
│   ├── env.py
│   └── versions/
│       ├── 001_create_core_tables.py
│       ├── 002_add_v011_tables.py
│       └── 003_seed_event_schemas.py
├── pulse/                       # FastAPI 后端
│   ├── main.py                  # 入口 + lifespan
│   ├── config.py                # pydantic-settings
│   ├── db.py                    # async engine + session
│   ├── models/                  # 9 个 ORM 模型
│   ├── schemas/                 # Pydantic 请求/响应
│   ├── routers/                 # 6 个路由模块
│   ├── services/                # 5 个核心服务
│   └── workers/                 # RQ worker
└── frontend/                    # Next.js 14
    └── app/
        ├── page.tsx             # Entity 列表
        ├── entities/[id]/       # 详情 + Context + Timeline + Outcome
        └── workflows/           # Workflow 运行记录
```

## MCP 工具（Claude Code）

- **Context7** — 实时查最新库文档（SQLAlchemy 2.0, FastAPI 0.111, RQ 1.16）
- **Firecrawl** — 抓取网页文档

详见 `claude.md`。

## 版本

- **v0.1** — 核心管道：Event → Assessment → Context
- **v0.1.1** — Workflow 投影 + Outcome 信号 + SalesAgent webhook 接入
- **v0.2** (计划) — Planning Engine + 向量检索 + WebSocket 推送
