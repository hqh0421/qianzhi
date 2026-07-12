# 千智项目文档目录

`doc/` 是项目文档统一入口。后续新增 PRD、技术方案、参考调研、进度记录都放在这里，不再散落到仓库根目录。

## 目录结构

| 目录 | 用途 |
| :--- | :--- |
| `doc/prd/` | 产品定位、PRD、路线图、场景规划 |
| `doc/tech/` | 技术选型、架构设计、开发规范、实现方案 |
| `doc/reference/` | 外部参考项目、竞品调研、资料索引 |
| `doc/PROJECT_STATUS.md` | 当前进度、已完成、待做、风险和验证记录 |

## 当前核心文档

| 文档 | 说明 |
| :--- | :--- |
| `doc/prd/v1.md` | 千智产品定位与 MVP 范围 |
| `doc/tech/TECH_STACK_SELECTION.md` | 当前技术栈与前后端分离架构说明 |
| `doc/tech/AGENT_TECH_IMPLEMENTATION.md` | 当前 AgentRuntime、workspace_agent、统一入口与工具体系实现 |
| `doc/reference/reference-projects-research.md` | Sim、n8n、Dify 参考项目调研 |
| `doc/WORKFLOW_GUARDRAILS_PROGRESS.md` | 工作流生成门禁、Sim 对齐和生成回归进度 |
| `doc/reference/agent-tool-calling-landscape-2026.md` | 主流 Agent 工具调用形态调研：`CLI + skill`、`MCP` 及其分层关系 |
| `doc/PROJECT_STATUS.md` | 项目进度台账和下一步执行清单 |

## 推荐连读

- 想看千智内部 agent 现状：先读 `doc/tech/AGENT_TECH_IMPLEMENTATION.md`
- 想看 skill / MCP / custom tool 在工作流里的定位：再读 `doc/tech/NODE_ELEMENTS.md`
- 想看外部行业判断和产品趋势：读 `doc/reference/agent-tool-calling-landscape-2026.md`
- 想看参考项目拆解：读 `doc/reference/reference-projects-research.md`

## 当前架构快照

```text
Next.js 前端 apps/web
  -> fetch('/api/v1/*')
  -> Next.js rewrites
  -> FastAPI 后端 backend/app
  -> SQLAlchemy / PostgreSQL / Redis / Celery 逐步补齐
```

当前前端继续保持已有工作台风格和交互；后端方向已调整为 Python FastAPI 独立服务。旧 Next Route Handlers 暂时保留为备份，但后续新增能力默认进入 FastAPI。

## 维护规则

- 产品设计、定位、路线图更新到 `doc/prd/`。
- 技术方案、架构变化、开发规范更新到 `doc/tech/`。
- 参考项目和竞品调研更新到 `doc/reference/`。
- 跨模块进度、风险、已验证事项优先更新 `doc/PROJECT_STATUS.md`。
- 文档必须使用 UTF-8 编码，中文不能出现乱码。
