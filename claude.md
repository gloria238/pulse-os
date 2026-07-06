# CLAUDE.md

## MCP 工具使用规则

- **查 API 用法、最新版本、函数签名** → 用 `context7`
  例："用 context7 查 SQLAlchemy 2.0 的 async session 写法"
  例："用 context7 查 RQ 的 job retry 配置参数"

- **抓具体网页、文档页面、GitHub README** → 用 `firecrawl`
  例："用 firecrawl 抓 https://python-rq.org/docs/exceptions/ 看异常处理"

- **写代码前如果不确定某个库的当前 API** → 必须先查，不要用记忆里的旧用法

### Pulse 技术栈高危版本坑（写代码前务必先查）
- SQLAlchemy 2.0 asyncio session（1.x 和 2.x 差异大）
- FastAPI lifespan 替代 on_startup 的写法
- Alembic async 迁移配置
- RQ job retry 和 dead letter queue 配置

---

1. Think Before Coding
Don't assume. Don't hide confusion. Surface tradeoffs.

Before implementing:

State your assumptions explicitly. If uncertain, ask.
If multiple interpretations exist, present them - don't pick silently.
If a simpler approach exists, say so. Push back when warranted.
If something is unclear, stop. Name what's confusing. Ask.
2. Simplicity First
Minimum code that solves the problem. Nothing speculative.

No features beyond what was asked.
No abstractions for single-use code.
No "flexibility" or "configurability" that wasn't requested.
No error handling for impossible scenarios.
If you write 200 lines and it could be 50, rewrite it.
Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

3. Surgical Changes
Touch only what you must. Clean up only your own mess.

When editing existing code:

Don't "improve" adjacent code, comments, or formatting.
Don't refactor things that aren't broken.
Match existing style, even if you'd do it differently.
If you notice unrelated dead code, mention it - don't delete it.
When your changes create orphans:

Remove imports/variables/functions that YOUR changes made unused.
Don't remove pre-existing dead code unless asked.
The test: Every changed line should trace directly to the user's request.

4. Goal-Driven Execution
Define success criteria. Loop until verified.

Transform tasks into verifiable goals:

"Add validation" → "Write tests for invalid inputs, then make them pass"
"Fix the bug" → "Write a test that reproduces it, then make it pass"
"Refactor X" → "Ensure tests pass before and after"
For multi-step tasks, state a brief plan:

1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

---

## v0.2 技术栈速查

| 层 | 技术 | 关键配置 |
|---|---|---|
| API | FastAPI 0.111 + Uvicorn | lifespan 模式启动 WebSocket + Qdrant |
| ORM | SQLAlchemy 2.0 async + Alembic | 连接池 20，asyncpg 驱动 |
| DB | PostgreSQL 16 | `wal_level=logical`，max_connections=20 |
| 队列 | RQ 1.16 + Redis 7 | `pulse-default` 队列，`enqueue_in` 延迟调度 |
| AI 聊天 | DeepSeek v4-pro / v4-flash | `openai.AsyncOpenAI`，`https://api.deepseek.com` |
| AI Embedding | SiliconFlow Qwen3-Embedding-4B | dim=1024，`https://api.siliconflow.cn/v1` |
| 向量库 | Qdrant 1.9 | collection `pulse_events`，COSINE 距离 |
| 图编排 | LangGraph 0.5.3 | StateGraph 4 节点，`graph.ainvoke()` |
| 定时任务 | APScheduler 3.10 | 独立 scheduler 容器，Redis 锁防重 |
| WebSocket | FastAPI 原生 + Redis Pub/Sub | `psubscribe` pattern 订阅 |
| 前端 | Next.js 14 + shadcn/ui + Tailwind | `@/*` 路径别名，Zinc 色调 |

### v0.2 AI 模型分配

| 模型 | 用途 |
|------|------|
| `deepseek-v4-pro` | Planning Node 1 (goal_decomposer)、Node 4 (plan_assembler) |
| `deepseek-v4-flash` | Planning Node 2 (task_generator)、Node 3 (prioritizer)、Assessment AI、Context Compiler |
| `Qwen/Qwen3-Embedding-4B` | 语义搜索 Embedding（SiliconFlow，dimensions=1024） |

### v0.2 关键设计约定

- **`asyncio.run()` 桥接模式**：RQ Worker 入口是 sync 函数，内部 `asyncio.run()` 调用 async 服务
- **`queue.enqueue_in` 延迟调度**：不用 `time.sleep`，避免阻塞 Worker 线程
- **Context 质量判断在入队前**：不在 RQ Job 内部 sleep 等待
- **Plan 超时 writeback 在 `finally` 块**：`idx_plans_entity_active` 唯一索引不能被僵尸 Plan 阻塞
- **`psubscribe` 不是 `subscribe`**：Redis pattern 订阅用 `psubscribe`，消息类型是 `pmessage`
- **`decision_outcomes.context_id` 可为 NULL**：Task 完成时可能无 Context
- **RLS 未启用**：保持显式 `WHERE tenant_id`，连接池隔离方案待日后专项
