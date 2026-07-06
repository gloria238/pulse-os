# Pulse OS

**v0.2** — Information Context Engine → Decision System

从信息上下文引擎到决策系统。实时摄取多源事件，AI 评估、聚合为实体上下文，LangGraph 推理生成执行计划，语义搜索发现隐含关联，Evolution Loop 驱动系统自我进化。

---

## 能力全景

| 能力维度 | v0.1 | v0.2 |
|---------|------|------|
| 事件摄入与规范化 | ✅ 结构化 GIN 索引 | ✅ 结构化 + 向量双索引 |
| AI 上下文生成 | ✅ DeepSeek 摘要 | ✅ DeepSeek 摘要 |
| 决策规划 | ❌ | ✅ LangGraph 4 步推理 Plan |
| 执行反馈闭环 | ❌ | ✅ Task→Event→Stale→Metrics |
| 评估器漂移监控 | ❌ | ✅ 每日 Cron + 告警 |
| 模型 A/B 对比 | ❌ | ✅ Analytics API |
| 语义搜索 | ❌ | ✅ Qdrant 向量搜索 |
| 实时推送 | 轮询 | WebSocket + Redis Pub/Sub |
| 多租户隔离 | 应用层 | 应用层（RLS 待专项） |

## 技术栈

| 层 | 技术 |
|---|---|
| API | FastAPI 0.111 + Uvicorn 0.30 |
| ORM | SQLAlchemy 2.0 (async) + Alembic |
| 数据库 | PostgreSQL 16 |
| 消息队列 | RQ 1.16 + Redis 7 |
| 向量库 | Qdrant 1.9 |
| AI 聊天 | DeepSeek v4-pro / v4-flash |
| AI Embedding | SiliconFlow Qwen3-Embedding-4B (dim=1024) |
| 图编排 | LangGraph 0.5.3 |
| 定时任务 | APScheduler 3.10 |
| 前端 | Next.js 14 App Router + shadcn/ui + Tailwind |

## 快速开始

### 前置条件

- Node.js ≥ 18
- Python ≥ 3.12
- Podman（或 Docker Desktop）

### 1. 安装 Podman（Windows）

```powershell
winget install RedHat.Podman
podman machine init --memory 4096 --cpus 2 --disk-size 20
podman machine start
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env，填入 API key
```

必填字段：
```env
POSTGRES_URL=postgresql+asyncpg://pulse:changeme@localhost:5432/pulse
REDIS_URL=redis://localhost:6379/0
DEEPSEEK_API_KEY=sk-your-deepseek-key
EMBEDDING_API_KEY=sk-your-siliconflow-key
EMBEDDING_BASE_URL=https://api.siliconflow.cn/v1
QDRANT_URL=http://localhost:6333
```

### 3. 启动后端

```bash
podman-compose build api worker scheduler
podman-compose up -d
```

启动 6 个服务：PostgreSQL、Redis、Qdrant、FastAPI、RQ Worker、Scheduler。

### 4. 数据库迁移

```bash
podman-compose exec -e PYTHONPATH=/app api alembic upgrade head
```

### 5. 验证

```bash
curl http://localhost:8000/health
# → {"status":"ok","db":"ok","redis":"ok"}
```

### 6. 启动前端

```bash
cd frontend
npm install
npm run dev        # → http://localhost:3000
```

## 核心机制

### Event → Context 数据流

```
POST /webhook/{source}
  ├─ raw_events（去重：partial unique index）
  ├─ events（规范化 + schema 校验）
  └─ [异步 RQ]
      ├─ assessments（system 规则 + AI DeepSeek）
      ├─ entity_index（更新索引 + 标记 stale）
      ├─ embed_event（SiliconFlow → Qdrant）
      └─ context rebuild（Redis 锁 + AI 摘要）
```

### Planning Engine（v0.2 核心）

```
POST /plans (entity_id + goal)
  ├─ 写入 plans 表 (status=generating)
  ├─ RQ enqueue create_plan_job
  │   └─ LangGraph 4-Node StateGraph
  │       ├─ Node 1: goal_decomposer   (deepseek-v4-pro)  ~8s
  │       ├─ Node 2: task_generator    (deepseek-v4-flash) ~20s
  │       ├─ Node 3: prioritizer       (deepseek-v4-flash) ~15s
  │       └─ Node 4: plan_assembler    (deepseek-v4-pro)  ~10s
  └─ Redis Pub/Sub → WebSocket → 前端进度
```

### Context 状态机

| 状态 | 含义 | GET 行为 |
|------|------|---------|
| `building` | 首次构建中 | 返回 status + eta_seconds |
| `fresh` | 当前可用 | 返回完整 context |
| `stale` | 有更新事件 | 返回旧版 + 后台触发重建 |
| `rebuilding` | 重建中 | 返回当前版本（若有） |

### 并发控制

- Context 重建：Redis `SET NX EX 90s`
- Plan 生成：`idx_plans_entity_active` partial unique index
- 漂移检测：Redis `SET NX EX 3600`
- Scheduler 单实例运行，多实例通过 Redis 锁互斥

## API 概览（24 个端点）

```
# v0.1 核心
GET  /health
POST /webhook/{source_type}
GET  /entities | POST /entities | GET /entities/{id}
GET  /contexts/{entity_id} | POST /contexts/{entity_id}/rebuild
POST /outcomes | GET /outcomes
GET  /workflows | GET /workflows/{run_id}
GET  /schemas | GET /schemas/{type}

# v0.2 Planning
POST /plans | GET /plans | GET /plans/{plan_id}
PUT  /plans/{plan_id}/activate | PUT /plans/{plan_id}/abandon
PUT  /tasks/{task_id}/status

# v0.2 Analytics
GET  /analytics/drift-log
GET  /analytics/model-comparison
GET  /analytics/outcome-summary

# v0.2 Search
GET  /events/semantic-search
GET  /entities/{id}/similar

# v0.2 WebSocket
WS   /ws/plans/{plan_id}
WS   /ws/contexts/{entity_id}
```

## 项目结构

```
pulseos/
├── docker-compose.yml           # 6 服务定义
├── .env.example
├── alembic/                     # 数据库迁移
│   ├── env.py
│   └── versions/                # 001-007，7 个迁移
├── pulse/                       # FastAPI 后端
│   ├── main.py                  # 入口 + lifespan + CORS
│   ├── config.py                # pydantic-settings
│   ├── db.py                    # async engine + session
│   ├── models/                  # 12 个 ORM 模型
│   ├── schemas/                 # Pydantic 请求/响应
│   ├── routers/                 # 9 个路由模块
│   ├── services/                # 8 个核心服务
│   └── workers/                 # RQ worker + scheduler + embed worker
├── frontend/                    # Next.js 14 + shadcn/ui
│   ├── app/
│   │   ├── entities/            # 实体列表 + 详情
│   │   ├── plans/               # 计划列表 + 详情 + Task 管理
│   │   ├── analytics/           # 漂移告警面板
│   │   └── search/              # 语义搜索
│   ├── components/
│   │   ├── ui/                  # shadcn 组件
│   │   ├── sidebar.tsx          # 侧边栏
│   │   └── page-header.tsx      # 页面标题栏
│   └── lib/
│       ├── api.ts               # API 客户端
│       └── utils.ts             # cn() 工具函数
└── pulse-os-v0.2-prd.md         # v0.2 产品需求文档
```

## MCP 工具（Claude Code）

- **Context7** — 实时查最新库文档
- **Firecrawl** — 抓取网页文档

## 版本

- **v0.1** — 核心管道：Event → Assessment → Context
- **v0.1.1** — Workflow 投影 + Outcome 信号
- **v0.2** — Planning Engine + Evolution Loop + 语义搜索 + shadcn/ui 前端
- **v0.3** (计划) — RLS 专项 + Plan 自动触发 + WebSocket 替换轮询
