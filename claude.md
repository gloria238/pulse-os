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


This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.
