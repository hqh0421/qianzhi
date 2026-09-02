# 千智项目文档

> 文档元数据：文档版本 1.0｜适用产品版本 跨版本｜状态 规范性总入口｜更新时间 2026-09-02｜上级入口 [文档总入口](README.md)

`doc/` 是千智项目文档的统一入口，按功能模块和文档类型组织。

代码事实校准入口：[`doc/CODE_SYNC_BASELINE.md`](CODE_SYNC_BASELINE.md)。产品、技术架构与进度的一一对应关系见[总映射](TECH_PROGRESS_MAP.md)。当表述冲突时，以当前代码、数据库迁移、测试和该基线为准。

Agent 规范性总架构入口：[`doc/tech/agent/AGENT_ARCHITECTURE.md`](tech/agent/AGENT_ARCHITECTURE.md)。版本信息与变更状态在文档内部维护。
主智能体工具面、子智能体工具所有权、快速路径和审核门禁的修改必须同步更新产品、技术、
事实基线、进度台账与回归测试，不能只修改提示词或单篇文档。

## 目录结构

| 目录 | 用途 |
| :--- | :--- |
| `doc/prd/` | 产品定位、PRD、路线图 |
| `doc/tech/` | 参考项目对齐的技术方案、架构决策与开发规范；见[技术方案索引](tech/README.md) |
| `doc/progress/` | 项目总进度及仍未完成的专项台账；已完成专项收口后删除，见[进度索引](progress/README.md) |
| `doc/reference/` | 外部参考项目、竞品调研、行业分析 |

## 文档事实层级

1. 当前代码、迁移和测试。
2. [`CODE_SYNC_BASELINE.md`](CODE_SYNC_BASELINE.md) 的跨模块事实摘要。
3. `doc/tech/` 当前实现说明。
4. `doc/progress/PROJECT_STATUS.md` 当前状态总览及仍在推进的专项台账。
5. `doc/prd/` 产品目标与范围。
6. `doc/reference/` 外部调研，不代表已经实现。

---

## 快速导航

方案与进度的对应关系见 [方案与进度映射](TECH_PROGRESS_MAP.md)。

### 产品文档

| 文档 | 说明 |
| :--- | :--- |
| [`doc/prd/PRODUCT_DIRECTION.md`](prd/PRODUCT_DIRECTION.md) | 跨版本产品总纲 — 超级智能体定位与固定执行架构 |
| [`doc/prd/v1/README.md`](prd/v1/README.md) | 千智 V1 产品规划总览 — 定位、模块、版本边界与里程碑 |
| [`doc/prd/v2/README.md`](prd/v2/README.md) | 千智 V2 产品规划总览 — 生产稳定性、企业治理与交付边界 |
| [`doc/prd/v1.md`](prd/v1.md) | V1 产品文档兼容入口 |
| [`doc/prd/USER_MANAGEMENT.md`](prd/USER_MANAGEMENT.md) | 用户管理产品方案 — 当前 ToC 基线、上线门禁与 ToB 企业路线 |

V1 分模块 PRD：

| 模块 | 文档 |
| :--- | :--- |
| 用户与工作区 | [`01-user-workspace.md`](prd/v1/01-user-workspace.md) |
| 统一 Agent 与会话 | [`02-agent-conversation.md`](prd/v1/02-agent-conversation.md) |
| 智能体库与智能生成 | [`09-agent-library-builder.md`](prd/v1/09-agent-library-builder.md) |
| 工作流自动化 | [`03-workflow-automation.md`](prd/v1/03-workflow-automation.md) |
| 知识库与 RAG | [`04-knowledge-rag.md`](prd/v1/04-knowledge-rag.md) |
| 文件资产 | [`05-file-assets.md`](prd/v1/05-file-assets.md) |
| 模型与配置 | [`06-model-configuration.md`](prd/v1/06-model-configuration.md) |
| 插件与集成 | [`07-plugins-integrations.md`](prd/v1/07-plugins-integrations.md) |
| 运行与治理 | [`08-operations-governance.md`](prd/v1/08-operations-governance.md) |

V2 生产化与高码专项：

| 模块 | 文档 |
| :--- | :--- |
| 工作流生产化 | [`03-workflow-production.md`](prd/v2/03-workflow-production.md) |
| 生产运行与治理 | [`08-production-governance.md`](prd/v2/08-production-governance.md) |
| Agent SDK、Harness 与高码开发 | [`09-agent-code-development.md`](prd/v2/09-agent-code-development.md) |
| 超级智能体 RPA | [`11-super-agent-rpa.md`](prd/v2/11-super-agent-rpa.md) |

### 技术文档（按功能模块）

完整领域分组和对应台账见 [技术方案索引](tech/README.md)。

| 模块 | 文档 | 说明 |
| :--- | :--- | :--- |
| Agent / Copilot | [`doc/tech/agent/AGENT_TECH_IMPLEMENTATION.md`](tech/agent/AGENT_TECH_IMPLEMENTATION.md) | AgentRuntime 内核、主从多智能体、统一入口 |
| Agent Harness | [`doc/tech/agent/AGENT_HARNESS_ARCHITECTURE.md`](tech/agent/AGENT_HARNESS_ARCHITECTURE.md) | 高码场景组装层：create_agent、middleware、backend、场景包 |
| AI 生成子智能体 | [`doc/tech/agent/AI_AGENT_GENERATION_ARCHITECTURE.md`](tech/agent/AI_AGENT_GENERATION_ARCHITECTURE.md) | 主流方案调研、能力目录、结构化草稿、校验、测试与发布 |
| 工作流引擎 | [`doc/tech/workflow/WORKFLOW_EXECUTION_ENGINE.md`](tech/workflow/WORKFLOW_EXECUTION_ENGINE.md) | 执行引擎方案、节点 handler 契约、DAG 校验 |
| 工作流输入契约 | [`doc/tech/workflow/WORKFLOW_NODE_INPUT_CONTRACT.md`](tech/workflow/WORKFLOW_NODE_INPUT_CONTRACT.md) | 节点定义、生成同构、入口输入、单节点依赖推导与变更门禁 |
| 工作流工具 | [`doc/tech/workflow/NODE_ELEMENTS.md`](tech/workflow/NODE_ELEMENTS.md) | 能力来源、核心节点 + 动态工具生态 |
| 节点开发 | [`doc/tech/workflow/NODE_DEV_STANDARDS.md`](tech/workflow/NODE_DEV_STANDARDS.md) | 节点开发规范、四步走流程、schema 字段 |
| 知识库 / RAG | [`doc/tech/knowledge/RAG_TECH_IMPLEMENTATION.md`](tech/knowledge/RAG_TECH_IMPLEMENTATION.md) | RAG 架构、检索管线、索引策略 |
| 文件系统 | [`doc/tech/platform/FILE_SYSTEM_IMPLEMENTATION.md`](tech/platform/FILE_SYSTEM_IMPLEMENTATION.md) | MinIO 工作区/资产域隔离、14 个 Agent 文件工具、API |
| 动态页面抓取 | [`doc/tech/integrations/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md`](tech/integrations/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md) | 简单联网 A、复杂 RPA B、公开接口发现与安全边界 |
| 超级智能体 RPA | [`doc/tech/agent/SUPER_AGENT_RPA_ARCHITECTURE.md`](tech/agent/SUPER_AGENT_RPA_ARCHITECTURE.md) | Browser Task、确定性执行、语义自愈、审批、登录态与 Browser Runner |
| 会话系统 | [`doc/tech/agent/CONVERSATION_SYSTEM.md`](tech/agent/CONVERSATION_SYSTEM.md) | 多 surface 隔离、并发锁、标题生成、幂等 |
| 插件集成 | [`doc/tech/integrations/PLUGIN_INTEGRATION_ARCHITECTURE.md`](tech/integrations/PLUGIN_INTEGRATION_ARCHITECTURE.md) | MCP/Skill/动态工具、工具发现 |
| SaaS 连接器 | [`doc/tech/integrations/SAAS_CONNECTOR_ARCHITECTURE.md`](tech/integrations/SAAS_CONNECTOR_ARCHITECTURE.md) | 七家可运行 Connector/MCP 的 OAuth、凭据、连接器与治理架构 |
| 插件市场 | [`doc/tech/integrations/THIRD_PARTY_APP_MARKETPLACE.md`](tech/integrations/THIRD_PARTY_APP_MARKETPLACE.md) | 三方应用目录、安装、授权、发布物与运行时绑定结构 |
| Skill 执行 | [`doc/tech/skills/SKILL_RUNNER_ARCHITECTURE.md`](tech/skills/SKILL_RUNNER_ARCHITECTURE.md) | 独立 runner、脚本执行、产物回传与 MinIO 隔离 |
| 内置 Skill | [`doc/tech/skills/BUILTIN_SKILLS_ARCHITECTURE.md`](tech/skills/BUILTIN_SKILLS_ARCHITECTURE.md) | Codex Skill 盘点、内置目录、版本与工作区物化方案 |
| 配置体系 | [`doc/tech/platform/CONFIGURATION_STRATEGY.md`](tech/platform/CONFIGURATION_STRATEGY.md) | 分层配置、模型目录、密钥管理 |
| 用户管理 | [`doc/tech/platform/USER_MANAGEMENT_REFERENCE.md`](tech/platform/USER_MANAGEMENT_REFERENCE.md) | Dify/Sim/RAGFlow 参考、Cookie 会话、工作区隔离与权限架构 |
| 技术栈 | [`doc/tech/platform/TECH_STACK_SELECTION.md`](tech/platform/TECH_STACK_SELECTION.md) | 前后端技术选型、分层架构 |
| 后端架构 | [`doc/tech/platform/backend-architecture.md`](tech/platform/backend-architecture.md) | 当前后端分层、API、数据模型与基础设施 |
| SSE 传输规范 | [`doc/tech/platform/SSE_TRANSPORT.md`](tech/platform/SSE_TRANSPORT.md) | 流式接口必须浏览器直连 FastAPI，禁止经过 Next 代理 |

### 进度台账

完整台账清单和更新约定见 [进度台账索引](progress/README.md)。

| 文档 | 说明 |
| :--- | :--- |
| [`doc/progress/PROJECT_STATUS.md`](progress/PROJECT_STATUS.md) | 项目总台账 — 模块状态、前后端分工、优先级、已知问题 |
| [`doc/tech/frontend/FRONTEND_ARCHITECTURE.md`](tech/frontend/FRONTEND_ARCHITECTURE.md) | 前端活架构、既定重构结论与当前结构债务 |
| [`doc/progress/RAG_PROGRESS.md`](progress/RAG_PROGRESS.md) | RAG 开发进度 — 模块详情、Dify/RAGFlow 对标 |
| [`doc/progress/AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md`](progress/AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) | 超级智能体附件问答优化 — 日志基线、主流对标、P0/P1/P2 开发与验收清单 |
| [`doc/progress/USER_MANAGEMENT_PROGRESS.md`](progress/USER_MANAGEMENT_PROGRESS.md) | 用户管理台账 — 认证、工作区隔离、成员和权限开发计划 |
| [`doc/progress/WORKFLOW_PRODUCTION_PROGRESS.md`](progress/WORKFLOW_PRODUCTION_PROGRESS.md) | 工作流唯一主台账 — V1 封板、节点契约、运行可靠性与 V2 生产治理 |
| [`doc/progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md`](progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md) | 动态页面抓取台账 — 当前能力、DPC 工作项、真实站点验证与剩余治理项 |

### 参考调研

| 文档 | 说明 |
| :--- | :--- |
| [`doc/reference/reference-projects-research.md`](reference/reference-projects-research.md) | Sim、n8n、Dify、LobeChat、Composio 等本地参考项目调研 |
| [`doc/reference/agent-tool-calling-landscape-2026.md`](reference/agent-tool-calling-landscape-2026.md) | Agent 工具调用形态行业调研 |

---

## 推荐连读

- **想了解产品全貌**：`doc/prd/v1/README.md`
- **想了解 Agent 核心**：`doc/tech/agent/AGENT_TECH_IMPLEMENTATION.md`
- **想了解 Agent Harness 与高码场景**：`doc/tech/agent/AGENT_HARNESS_ARCHITECTURE.md` → `doc/prd/v2/09-agent-code-development.md`
- **想了解工作流**：`doc/tech/workflow/WORKFLOW_NODE_INPUT_CONTRACT.md` → `doc/tech/workflow/NODE_ELEMENTS.md` → `doc/tech/workflow/WORKFLOW_EXECUTION_ENGINE.md`
- **想了解 RAG**：`doc/tech/knowledge/RAG_TECH_IMPLEMENTATION.md` + `doc/progress/RAG_PROGRESS.md`
- **想了解知识图谱 / Graph RAG**：`doc/tech/knowledge/GRAPH_RAG_KNOWLEDGE_GRAPH_ARCHITECTURE.md` + `doc/progress/GRAPH_RAG_PROGRESS.md`
- **想了解文件系统**：`doc/tech/platform/FILE_SYSTEM_IMPLEMENTATION.md`
- **想了解动态页面抓取**：`doc/tech/integrations/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md` → `doc/progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md`
- **想建设超级智能体 RPA**：`doc/prd/v2/11-super-agent-rpa.md` → `doc/tech/agent/SUPER_AGENT_RPA_ARCHITECTURE.md` → `doc/progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md`
- **想了解会话系统**：`doc/tech/agent/CONVERSATION_SYSTEM.md`
- **想了解插件集成**：`doc/tech/integrations/PLUGIN_INTEGRATION_ARCHITECTURE.md`
- **想规划钉钉、Gmail、飞书连接器**：`doc/tech/integrations/SAAS_CONNECTOR_ARCHITECTURE.md`
- **想完善三方应用插件市场**：`doc/tech/integrations/THIRD_PARTY_APP_MARKETPLACE.md`
- **想了解可执行 Skill**：`doc/tech/skills/SKILL_RUNNER_ARCHITECTURE.md`
- **想了解内置通用 Skill**：`doc/tech/skills/BUILTIN_SKILLS_ARCHITECTURE.md`
- **想了解用户、工作区与权限**：`doc/prd/USER_MANAGEMENT.md` → `doc/tech/platform/USER_MANAGEMENT_REFERENCE.md` → `doc/progress/USER_MANAGEMENT_PROGRESS.md`
- **想看行业调研**：`doc/reference/agent-tool-calling-landscape-2026.md`

---

## 当前架构

```text
Next.js 前端 frontend (port 3000)
  → 普通 API：fetch('/api/v1/*') → Next.js rewrites → FastAPI
  → SSE API：浏览器直连 FastAPI（开发环境 port 18080）
FastAPI 后端 backend/app
  → PostgreSQL + Redis + Celery + MinIO
```

## 维护规则

- 产品设计、PRD 更新到 `doc/prd/`；V1 模块文档统一维护在 `doc/prd/v1/`。
- 技术方案、架构文档、开发规范更新到 `doc/tech/`。
- 跨模块状态更新到 `doc/progress/PROJECT_STATUS.md`；只有尚未闭环的专项才在 `doc/progress/` 保留独立台账。
- 参考调研、竞品分析更新到 `doc/reference/`。
- 文档必须使用 UTF-8 编码，中文不能出现乱码。
- 新增功能模块时，同步在 `doc/tech/` 创建技术文档，在本 README 补充导航。
- 新增或调整技术方案时，必须在 [方案与进度映射](TECH_PROGRESS_MAP.md) 指定主进度台账。
- 专项完成后将最终结论同步到 `PROJECT_STATUS.md`，实现约束同步到技术文档，然后删除详细进度流水及其引用。
Graph RAG、知识图谱和图向量统一维护在 [`doc/progress/GRAPH_RAG_PROGRESS.md`](progress/GRAPH_RAG_PROGRESS.md)。
