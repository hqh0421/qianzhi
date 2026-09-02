# 产品、技术架构与进度映射

> 文档元数据：文档版本 1.0｜适用产品版本 跨版本｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [文档总入口](README.md)

更新时间：2026-08-28

本表是 `doc/` 的领域导航。产品文档定义范围，技术文档定义实现与约束，[项目总览](progress/PROJECT_STATUS.md)记录跨模块当前状态；只有仍未完成的专项才保留独立进度台账。

| 产品域 | 产品文档 | 主技术架构 | 当前进度入口 |
| :--- | :--- | :--- | :--- |
| 产品总纲与版本边界 | [产品方向](prd/PRODUCT_DIRECTION.md)、[V1](prd/v1/README.md)、[V2](prd/v2/README.md) | [技术栈](tech/platform/TECH_STACK_SELECTION.md)、[后端架构](tech/platform/backend-architecture.md) | [项目总览](progress/PROJECT_STATUS.md) |
| 平台整体安全 | [V2 安全产品规划](prd/v2/12-platform-security.md) | [整体安全技术架构](tech/platform/PLATFORM_SECURITY_ARCHITECTURE.md)、[用户与权限](tech/platform/USER_MANAGEMENT_REFERENCE.md)、[配置与密钥](tech/platform/CONFIGURATION_STRATEGY.md) | [项目总览](progress/PROJECT_STATUS.md) |
| 用户、工作区与权限 | [用户管理](prd/USER_MANAGEMENT.md)、[V1 用户工作区](prd/v1/01-user-workspace.md) | [用户与权限](tech/platform/USER_MANAGEMENT_REFERENCE.md)、[配置与密钥](tech/platform/CONFIGURATION_STRATEGY.md) | [用户管理](progress/USER_MANAGEMENT_PROGRESS.md) |
| 超级智能体与会话 | [V1 封板基线](prd/v1/02-agent-conversation.md)、[V2 职责模型与验收](prd/v2/14-agent-model-policy-and-acceptance.md) | [Agent 总体架构](tech/agent/AGENT_ARCHITECTURE.md)、[Agent Runtime](tech/agent/AGENT_TECH_IMPLEMENTATION.md)、[会话系统](tech/agent/CONVERSATION_SYSTEM.md) | [项目总览](progress/PROJECT_STATUS.md)、[附件 QA](progress/AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) |
| 智能体库与高码开发 | [V1 智能体库](prd/v1/09-agent-library-builder.md)、[V2 高码开发](prd/v2/09-agent-code-development.md) | [AI Agent 生成](tech/agent/AI_AGENT_GENERATION_ARCHITECTURE.md) | [项目总览](progress/PROJECT_STATUS.md) |
| Agent SDK、Harness 与高码开发 | [V2 统一规划](prd/v2/09-agent-code-development.md) | [Agent Harness 技术架构](tech/agent/AGENT_HARNESS_ARCHITECTURE.md)、[AI Agent 生成](tech/agent/AI_AGENT_GENERATION_ARCHITECTURE.md) | [项目总览](progress/PROJECT_STATUS.md) |
| 工作流与 Workflow App | [V1 工作流](prd/v1/03-workflow-automation.md)、[V2 工作流生产化](prd/v2/03-workflow-production.md) | [Workflow-as-Tool](tech/workflow/WORKFLOW_AS_TOOL_ARCHITECTURE.md)、[执行引擎](tech/workflow/WORKFLOW_EXECUTION_ENGINE.md)、[节点体系](tech/workflow/NODE_ELEMENTS.md) | [工作流生产化](progress/WORKFLOW_PRODUCTION_PROGRESS.md) |
| 知识库与 Graph RAG | [V1 知识库](prd/v1/04-knowledge-rag.md) | [RAG](tech/knowledge/RAG_TECH_IMPLEMENTATION.md)、[Graph RAG](tech/knowledge/GRAPH_RAG_KNOWLEDGE_GRAPH_ARCHITECTURE.md) | [RAG](progress/RAG_PROGRESS.md)、[Graph RAG](progress/GRAPH_RAG_PROGRESS.md) |
| 文件与附件 | [V1 文件](prd/v1/05-file-assets.md) | [文件系统](tech/platform/FILE_SYSTEM_IMPLEMENTATION.md) | [项目总览](progress/PROJECT_STATUS.md)、[附件 QA](progress/AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) |
| 模型与配置 | [V1 模型配置](prd/v1/06-model-configuration.md) | [配置与密钥](tech/platform/CONFIGURATION_STRATEGY.md) | [项目总览](progress/PROJECT_STATUS.md) |
| 插件、Skill、MCP 与 SaaS | [V1 插件与集成](prd/v1/07-plugins-integrations.md)、[V2](prd/v2/README.md) | [插件集成](tech/integrations/PLUGIN_INTEGRATION_ARCHITECTURE.md)、[SaaS 连接器](tech/integrations/SAAS_CONNECTOR_ARCHITECTURE.md)、[第三方市场](tech/integrations/THIRD_PARTY_APP_MARKETPLACE.md)、[Skill Runner](tech/skills/SKILL_RUNNER_ARCHITECTURE.md) | [项目总览](progress/PROJECT_STATUS.md) |
| 动态网页、联网与超级智能体 RPA | [V2 联网与 Skill 可靠性](prd/v2/10-web-and-skill-reliability.md)、[V2 RPA](prd/v2/11-super-agent-rpa.md) | [动态页面抓取](tech/integrations/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md)、[超级智能体 RPA](tech/agent/SUPER_AGENT_RPA_ARCHITECTURE.md)、[联网查询节点](tech/workflow/WORKFLOW_SEARCH_NODE.md) | [动态页面抓取](progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md) |
| 运行与治理 | [V1 运行治理](prd/v1/08-operations-governance.md)、[V2 生产治理](prd/v2/08-production-governance.md) | [日志](tech/platform/LOGGING_ARCHITECTURE.md)、[SSE](tech/platform/SSE_TRANSPORT.md)、[后端架构](tech/platform/backend-architecture.md) | [项目总览](progress/PROJECT_STATUS.md)、[工作流生产化](progress/WORKFLOW_PRODUCTION_PROGRESS.md) |
| 前端架构 | 各模块 PRD | [前端架构](tech/frontend/FRONTEND_ARCHITECTURE.md) | [项目总览](progress/PROJECT_STATUS.md) |

## 收口规则

```text
需求边界变化 → 对应 PRD
实现或约束变化 → 对应技术文档 + CODE_SYNC_BASELINE
当前状态变化 → PROJECT_STATUS 或仍在推进的专项台账
专项完成 → 总览吸收结论 → 删除专项进度及引用
```

- 通用后端、V1 插件市场和旧 Copilot 场景清单已完成或取消独立维护，最终结论已并入项目总览。
- Graph RAG、工作流生产化、用户管理、附件 QA 与动态抓取仍有明确 V2/专项缺口，因此继续保留台账。
- 代码、数据库迁移和自动化测试是最终事实来源；文档冲突时先修正文档，不建立第二份完成清单。
