# 技术方案索引

`doc/tech/` 保存千智的技术方案、参考项目对齐结论、实现边界和开发规范。它回答“准备怎么做、为什么这样做”；模块真实完成度必须查看对应的 [进度台账](../progress/README.md) 与 [代码事实基线](../CODE_SYNC_BASELINE.md)。

## 使用规则

1. 外部项目的架构、交互或代码参考先沉淀为本目录方案，注明采用边界，不能写成千智已实现能力。
2. 方案进入开发后，必须在 `doc/progress/` 建立或关联对应台账；状态、测试结果和遗留项只更新台账。
3. 代码、迁移或测试改变事实时，先更新 [代码事实基线](../CODE_SYNC_BASELINE.md)，再同步方案和台账。

## 按领域查阅

| 领域 | 方案与规范 | 对应进度台账 |
| :--- | :--- | :--- |
| 平台基础 | [技术栈](TECH_STACK_SELECTION.md)、[后端架构](backend-architecture.md)、[配置体系](CONFIGURATION_STRATEGY.md)、[日志架构](LOGGING_ARCHITECTURE.md)、[SSE](SSE_TRANSPORT.md) | [项目总览](../progress/PROJECT_STATUS.md)、[后端](../progress/BACKEND_PROGRESS.md)、[前端](../progress/FRONTEND_PROGRESS.md) |
| Agent 与会话 | [V1 架构基线](AGENT_V1_ARCHITECTURE_BASELINE.md)、[Agent 技术实现](AGENT_TECH_IMPLEMENTATION.md)、[AI Agent 生成](AI_AGENT_GENERATION_ARCHITECTURE.md)、[会话系统](CONVERSATION_SYSTEM.md) | [后端](../progress/BACKEND_PROGRESS.md)、[前端](../progress/FRONTEND_PROGRESS.md)、[附件 QA](../progress/AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) |
| 工作流 | [Workflow-as-Tool](WORKFLOW_AS_TOOL_ARCHITECTURE.md)、[执行引擎](WORKFLOW_EXECUTION_ENGINE.md)、[节点体系](NODE_ELEMENTS.md)、[节点开发规范](NODE_DEV_STANDARDS.md) | [工作流护栏](../progress/WORKFLOW_GUARDRAILS_PROGRESS.md)、[Copilot 场景可靠性](../progress/COPILOT_SCENARIO_RELIABILITY_TEST.md) |
| 知识、文件与网页 | [RAG](RAG_TECH_IMPLEMENTATION.md)、[知识图谱与 Graph RAG](GRAPH_RAG_KNOWLEDGE_GRAPH_ARCHITECTURE.md)、[文件系统](FILE_SYSTEM_IMPLEMENTATION.md)、[动态页面抓取](DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md) | [RAG](../progress/RAG_PROGRESS.md)、[Graph RAG](../progress/GRAPH_RAG_PROGRESS.md)、[动态页面抓取](../progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md)、[后端](../progress/BACKEND_PROGRESS.md) |
| 插件与 Skill | [插件集成](PLUGIN_INTEGRATION_ARCHITECTURE.md)、[Skill Runner](SKILL_RUNNER_ARCHITECTURE.md)、[内置 Skill](BUILTIN_SKILLS_ARCHITECTURE.md) | [后端](../progress/BACKEND_PROGRESS.md)、[前端](../progress/FRONTEND_PROGRESS.md)、[项目总览](../progress/PROJECT_STATUS.md) |
| 三方应用生态 | [SaaS 连接器](SAAS_CONNECTOR_ARCHITECTURE.md)、[第三方应用插件市场](THIRD_PARTY_APP_MARKETPLACE.md) | [集成与插件市场](../progress/INTEGRATIONS_MARKETPLACE_PROGRESS.md) |
| 身份与工作区 | [用户管理参考](USER_MANAGEMENT_REFERENCE.md) | [用户管理](../progress/USER_MANAGEMENT_PROGRESS.md) |

完整对应关系见 [方案与进度映射](../TECH_PROGRESS_MAP.md)。
