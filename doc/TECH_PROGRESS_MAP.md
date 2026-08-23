# 产品、技术架构与进度台账映射

更新时间：2026-08-14

本表是 `doc/` 的领域导航。每个产品域指定产品目标、主技术架构和唯一主进度台账；代码、迁移和测试仍是最终事实来源。

| 产品域 | 产品文档 | 主技术架构 | 主进度台账 | 辅助文档 |
| :--- | :--- | :--- | :--- | :--- |
| 产品总纲与版本边界 | [产品方向](prd/PRODUCT_DIRECTION.md)、[V1](prd/v1/README.md)、[V2](prd/v2/README.md) | [技术栈](tech/TECH_STACK_SELECTION.md)、[后端架构](tech/backend-architecture.md) | [项目总览](progress/PROJECT_STATUS.md) | [代码事实基线](CODE_SYNC_BASELINE.md) |
| 用户与工作区 | [V1 用户与工作区](prd/v1/01-user-workspace.md)、[跨版本用户管理](prd/USER_MANAGEMENT.md) | [身份、工作区与权限](tech/USER_MANAGEMENT_REFERENCE.md) | [用户管理](progress/USER_MANAGEMENT_PROGRESS.md) | 配置、安全和对象存储章节 |
| 超级智能体与会话 | [V1 Agent 与会话](prd/v1/02-agent-conversation.md) | [V1 架构基线](tech/AGENT_V1_ARCHITECTURE_BASELINE.md)、[Agent Runtime](tech/AGENT_TECH_IMPLEMENTATION.md)、[会话系统](tech/CONVERSATION_SYSTEM.md)、[前端架构](tech/FRONTEND_ARCHITECTURE.md) | [后端](progress/BACKEND_PROGRESS.md) | [项目总览](progress/PROJECT_STATUS.md)、[附件 QA](progress/AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) |
| 智能体库与生成 | [V1 智能体库](prd/v1/09-agent-library-builder.md)、[V2 高码开发](prd/v2/09-agent-code-development.md) | [AI Agent 生成](tech/AI_AGENT_GENERATION_ARCHITECTURE.md) | [项目总览](progress/PROJECT_STATUS.md) | 后端、前端台账 |
| 工作流与 Workflow App | [V1 工作流](prd/v1/03-workflow-automation.md)、[V2 工作流生产化](prd/v2/03-workflow-production.md) | [Workflow-as-Tool](tech/WORKFLOW_AS_TOOL_ARCHITECTURE.md)、[执行引擎](tech/WORKFLOW_EXECUTION_ENGINE.md)、[节点体系](tech/NODE_ELEMENTS.md)、[节点规范](tech/NODE_DEV_STANDARDS.md) | [工作流生产化](progress/WORKFLOW_PRODUCTION_PROGRESS.md) | [Copilot 场景可靠性](progress/COPILOT_SCENARIO_RELIABILITY_TEST.md) |
| 知识库与 RAG | [V1 知识库与 RAG](prd/v1/04-knowledge-rag.md) | [RAG 技术实现](tech/RAG_TECH_IMPLEMENTATION.md) | [RAG](progress/RAG_PROGRESS.md) | 项目总览 |
| Graph RAG | [V1 知识库与 RAG](prd/v1/04-knowledge-rag.md) | [知识图谱与 Graph RAG](tech/GRAPH_RAG_KNOWLEDGE_GRAPH_ARCHITECTURE.md) | [Graph RAG](progress/GRAPH_RAG_PROGRESS.md) | RAG 台账 |
| 文件与附件 | [V1 文件资产](prd/v1/05-file-assets.md) | [文件系统](tech/FILE_SYSTEM_IMPLEMENTATION.md) | [附件 QA](progress/AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) | 后端、前端台账 |
| 模型与配置 | [V1 模型配置](prd/v1/06-model-configuration.md) | [配置与密钥](tech/CONFIGURATION_STRATEGY.md) | [项目总览](progress/PROJECT_STATUS.md) | 后端、前端台账 |
| 插件、Skill 与 MCP | [V1 插件与集成](prd/v1/07-plugins-integrations.md) | [插件集成](tech/PLUGIN_INTEGRATION_ARCHITECTURE.md)、[Skill Runner](tech/SKILL_RUNNER_ARCHITECTURE.md)、[内置 Skill](tech/BUILTIN_SKILLS_ARCHITECTURE.md) | [集成与插件市场](progress/INTEGRATIONS_MARKETPLACE_PROGRESS.md) | 后端、前端台账 |
| SaaS 连接器与市场 | [V1 插件与集成](prd/v1/07-plugins-integrations.md) | [SaaS 连接器](tech/SAAS_CONNECTOR_ARCHITECTURE.md)、[第三方市场](tech/THIRD_PARTY_APP_MARKETPLACE.md) | [集成与插件市场](progress/INTEGRATIONS_MARKETPLACE_PROGRESS.md) | [验收记录](acceptance/GITHUB_MCP_ACCEPTANCE_2026-08-11.md) |
| 运行与治理 | [V1 运行治理](prd/v1/08-operations-governance.md)、[V2 生产治理](prd/v2/08-production-governance.md) | [日志](tech/LOGGING_ARCHITECTURE.md)、[SSE](tech/SSE_TRANSPORT.md)、[后端架构](tech/backend-architecture.md) | [项目总览](progress/PROJECT_STATUS.md) | 工作流、用户管理台账 |
| 动态网页与联网 | Agent/工作流产品能力的一部分 | [动态页面抓取](tech/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md)、[联网查询节点](tech/WORKFLOW_SEARCH_NODE.md) | [动态页面抓取](progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md) | 后端台账 |

## 合并后的唯一入口

- 工作流节点现状、能力分层和增强原则统一在 `NODE_ELEMENTS.md`；旧节点分析、总结和增强计划已删除。
- 工作流进度统一在 `WORKFLOW_PRODUCTION_PROGRESS.md`；旧护栏台账已合并。
- Graph RAG、知识图谱和图向量进度统一在 `GRAPH_RAG_PROGRESS.md`。
- 外部项目比较只放 `reference/` 或技术文档的“参考依据”，不能作为当前实现清单。

## 同步顺序

```text
产品范围变化 → PRD
架构或契约变化 → tech
代码、迁移、测试完成 → 对应主进度台账
跨模块事实变化 → CODE_SYNC_BASELINE → PROJECT_STATUS
```
