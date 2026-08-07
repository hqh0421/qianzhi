# 技术方案与进度台账映射

更新时间：2026-08-03

本映射用于把 `doc/tech/` 的参考项目方案与 `doc/progress/` 的实施台账对应起来。一个方案可以关联多个跨模块台账，但插件市场及三方应用集成只允许一个主台账。当前统一校准日为 2026-08-03，历史日期保留为演进记录。

| 技术方案 | 主进度台账 | 辅助台账 | 维护边界 |
| :--- | :--- | :--- | :--- |
| [技术栈](tech/TECH_STACK_SELECTION.md)、[后端架构](tech/backend-architecture.md)、[配置体系](tech/CONFIGURATION_STRATEGY.md)、[SSE](tech/SSE_TRANSPORT.md) | [项目总览](progress/PROJECT_STATUS.md) | [后端](progress/BACKEND_PROGRESS.md)、[前端](progress/FRONTEND_PROGRESS.md) | 基础架构、部署和跨层约束 |
| [V1 Agent 架构基线](tech/AGENT_V1_ARCHITECTURE_BASELINE.md)、[Agent 技术实现](tech/AGENT_TECH_IMPLEMENTATION.md)、[AI Agent 生成](tech/AI_AGENT_GENERATION_ARCHITECTURE.md)、[会话系统](tech/CONVERSATION_SYSTEM.md) | [后端](progress/BACKEND_PROGRESS.md) | [前端](progress/FRONTEND_PROGRESS.md)、[附件 QA](progress/AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) | Agent Runtime、主子智能体职责、工具所有权、会话、Agent 生成与附件体验 |
| [Workflow-as-Tool](tech/WORKFLOW_AS_TOOL_ARCHITECTURE.md)、[执行引擎](tech/WORKFLOW_EXECUTION_ENGINE.md)、[节点体系](tech/NODE_ELEMENTS.md)、[节点开发规范](tech/NODE_DEV_STANDARDS.md) | [工作流生产化](progress/WORKFLOW_PRODUCTION_PROGRESS.md) | [工作流护栏](progress/WORKFLOW_GUARDRAILS_PROGRESS.md)、[Copilot 场景可靠性](progress/COPILOT_SCENARIO_RELIABILITY_TEST.md)、后端/前端台账 | 节点 schema、单节点执行、数据映射、发布与运行治理；核心链路已实现，跨进程队列、可靠取消和生产验证待补 |
| [RAG](tech/RAG_TECH_IMPLEMENTATION.md) | [RAG](progress/RAG_PROGRESS.md) | 项目总览 | 知识库、解析、索引、检索与质量 |
| [知识图谱与 Graph RAG](tech/GRAPH_RAG_KNOWLEDGE_GRAPH_ARCHITECTURE.md) | [Graph RAG](progress/GRAPH_RAG_PROGRESS.md)、[知识图谱与图向量](progress/KNOWLEDGE_GRAPH_VECTOR_PROGRESS.md) | [RAG](progress/RAG_PROGRESS.md)、项目总览 | 实体、关系、事实、来源、图增强检索与专用图存储评估；PostgreSQL + PgVector Graph RAG 已落地，专用图存储仍在评估 |
| [文件系统](tech/FILE_SYSTEM_IMPLEMENTATION.md) | [后端](progress/BACKEND_PROGRESS.md) | [前端](progress/FRONTEND_PROGRESS.md)、附件 QA | 工作区文件、MinIO、附件和 Agent 文件工具 |
| [插件集成](tech/PLUGIN_INTEGRATION_ARCHITECTURE.md)、[Skill Runner](tech/SKILL_RUNNER_ARCHITECTURE.md)、[内置 Skill](tech/BUILTIN_SKILLS_ARCHITECTURE.md) | [后端](progress/BACKEND_PROGRESS.md) | [前端](progress/FRONTEND_PROGRESS.md)、项目总览 | Skill、MCP、动态工具和独立执行器 |
| [SaaS 连接器](tech/SAAS_CONNECTOR_ARCHITECTURE.md)、[第三方应用插件市场](tech/THIRD_PARTY_APP_MARKETPLACE.md) | [集成与插件市场](progress/INTEGRATIONS_MARKETPLACE_PROGRESS.md) | 后端/前端台账、项目总览 | Gmail/飞书/钉钉 P0 已完成；继续追踪真实租户门禁、事件能力与市场治理 |
| [用户管理参考](tech/USER_MANAGEMENT_REFERENCE.md) | [用户管理](progress/USER_MANAGEMENT_PROGRESS.md) | 项目总览 | 身份、工作区、成员、角色、能力和审计 |
| [动态网页抓取/RPA](tech/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md) | [动态页面抓取](progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md) | 后端、项目总览 | 网页搜索、公开接口发现、浏览器与 RPA 边界 |

## 维护流程

```text
外部参考 / 新需求
  → tech：更新方案、边界、架构和验收目标
  → 实施：代码、迁移、测试
  → progress：更新状态、证据、风险和下一步
  → CODE_SYNC_BASELINE：同步跨模块实现事实
  → PROJECT_STATUS：更新仅需跨模块关注的摘要
```

新模块进入开发前，应至少拥有一篇技术方案和一个明确的主进度台账；若只是很小的改动，可复用已有主台账并在其中建立小节。
# Graph RAG 代码已落地；专项台账仅保留 [`doc/progress/GRAPH_RAG_PROGRESS.md`](progress/GRAPH_RAG_PROGRESS.md) 与 [`doc/progress/KNOWLEDGE_GRAPH_VECTOR_PROGRESS.md`](progress/KNOWLEDGE_GRAPH_VECTOR_PROGRESS.md)
