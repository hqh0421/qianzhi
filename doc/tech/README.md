# 千智技术架构总入口

> 文档元数据：文档版本 2.0｜适用产品版本 V2｜状态 规范性总入口｜更新时间 2026-09-02｜上级入口 [文档总入口](../README.md)

`doc/tech/` 只维护架构、契约、边界和开发规范；跨模块完成度与最终验收进入[项目总览](../progress/PROJECT_STATUS.md)，只有未闭环专项保留独立台账。代码事实冲突时，以代码、迁移、测试和[代码事实基线](../CODE_SYNC_BASELINE.md)为准。

## 阅读规则

1. 先从产品文档确认版本范围，再阅读对应技术架构。
2. 技术文档中的“当前实现”只做摘要，并链接项目总览或仍在推进的唯一专项台账。
3. 调研比较不能写成已实现能力；长期调研移入 `doc/reference/`。
4. 同一能力不得在多篇技术文档维护独立状态表。

## 文档管理标准

1. `doc/tech/README.md` 是唯一总入口；新增技术架构必须先归入模块目录并登记到对应模块索引，再挂到本页。
2. 总架构和持续维护文档使用中性文件名，文件名不包含 V1/V2；版本信息只写在正文元数据中。
3. 每篇文档必须在一级标题后包含：`文档版本`、`适用产品版本`、`状态`、`更新时间`、`上级入口`。
4. 文档版本使用 `主版本.次版本`：架构边界或兼容性变化升级主版本，补充说明和非破坏性调整升级次版本。
5. 产品范围写入 `doc/prd/v2/`，技术设计写入 `doc/tech/<module>/`，实现进度写入 `doc/progress/`，调研材料写入 `doc/reference/`。
6. 移动或重命名文档必须同步修复全仓引用并通过 Markdown 本地链接检查；禁止保留两个内容重叠的“总架构”。

## 模块入口

| 模块 | 模块索引 | 负责范围 |
| :--- | :--- | :--- |
| Agent | [agent](agent/README.md) | 主从架构、运行时、会话、提示词、Harness、RPA |
| Workflow | [workflow](workflow/README.md) | 执行引擎、节点契约、Workflow-as-Tool |
| Knowledge | [knowledge](knowledge/README.md) | RAG 与 Graph RAG |
| Platform | [platform](platform/README.md) | 后端、安全、配置、文件、日志、SSE、用户权限 |
| Integrations | [integrations](integrations/README.md) | 插件、SaaS、MCP、动态网页和应用市场 |
| Skills | [skills](skills/README.md) | 内置 Skill 与隔离执行器 |
| Frontend | [frontend](frontend/README.md) | 前端分层、状态和交互架构 |

## 产品对应的技术架构

| 产品能力 | 主技术文档 | 补充规范 | 主进度台账 |
| :--- | :--- | :--- | :--- |
| 用户、工作区、权限 | [用户管理与权限](platform/USER_MANAGEMENT_REFERENCE.md) | [配置与密钥](platform/CONFIGURATION_STRATEGY.md) | [用户管理](../progress/USER_MANAGEMENT_PROGRESS.md) |
| 平台整体安全 | [整体安全技术架构](platform/PLATFORM_SECURITY_ARCHITECTURE.md) | [用户管理与权限](platform/USER_MANAGEMENT_REFERENCE.md)、[配置与密钥](platform/CONFIGURATION_STRATEGY.md)、[日志](platform/LOGGING_ARCHITECTURE.md) | [项目总览](../progress/PROJECT_STATUS.md) |
| 全局主 Agent、工作流局部编排器、子智能体与会话 | [Agent 总体架构](agent/AGENT_ARCHITECTURE.md)、[Agent Runtime](agent/AGENT_TECH_IMPLEMENTATION.md)、[系统提示词工程](agent/SYSTEM_PROMPT_ENGINEERING_ARCHITECTURE.md)、[会话系统](agent/CONVERSATION_SYSTEM.md) | [SSE](platform/SSE_TRANSPORT.md)、[主流 Agent 框架对比](agent/AGENT_FRAMEWORK_COMPARISON.md) | [项目总览](../progress/PROJECT_STATUS.md)、[附件 QA](../progress/AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) |
| 智能体库与生成 | [AI Agent 生成](agent/AI_AGENT_GENERATION_ARCHITECTURE.md) | V1 基线、Agent Runtime | [项目总览](../progress/PROJECT_STATUS.md) |
| Agent SDK、Harness 与高码开发 | [Agent Harness](agent/AGENT_HARNESS_ARCHITECTURE.md)、[AI Agent 生成](agent/AI_AGENT_GENERATION_ARCHITECTURE.md) | [V2 统一规划](../prd/v2/09-agent-code-development.md) | [项目总览](../progress/PROJECT_STATUS.md) |
| 工作流、流程应用 | [统一节点输入契约](workflow/WORKFLOW_NODE_INPUT_CONTRACT.md)、[Workflow-as-Tool](workflow/WORKFLOW_AS_TOOL_ARCHITECTURE.md)、[执行引擎](workflow/WORKFLOW_EXECUTION_ENGINE.md) | [节点体系](workflow/NODE_ELEMENTS.md)、[节点开发规范](workflow/NODE_DEV_STANDARDS.md)、[联网查询节点](workflow/WORKFLOW_SEARCH_NODE.md) | [工作流生产化](../progress/WORKFLOW_PRODUCTION_PROGRESS.md) |
| 知识库、RAG、Graph RAG | [RAG](knowledge/RAG_TECH_IMPLEMENTATION.md)、[Graph RAG](knowledge/GRAPH_RAG_KNOWLEDGE_GRAPH_ARCHITECTURE.md) | [文件系统](platform/FILE_SYSTEM_IMPLEMENTATION.md) | [RAG](../progress/RAG_PROGRESS.md)、[Graph RAG](../progress/GRAPH_RAG_PROGRESS.md) |
| 文件与附件 | [文件系统](platform/FILE_SYSTEM_IMPLEMENTATION.md) | RAG、Agent Runtime | [附件 QA](../progress/AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) |
| 插件、Skill、MCP | [插件集成](integrations/PLUGIN_INTEGRATION_ARCHITECTURE.md)、[Skill Runner](skills/SKILL_RUNNER_ARCHITECTURE.md)、[内置 Skill](skills/BUILTIN_SKILLS_ARCHITECTURE.md) | [配置与密钥](platform/CONFIGURATION_STRATEGY.md) | [项目总览](../progress/PROJECT_STATUS.md) |
| SaaS 连接器和市场 | [SaaS 连接器](integrations/SAAS_CONNECTOR_ARCHITECTURE.md)、[第三方市场](integrations/THIRD_PARTY_APP_MARKETPLACE.md) | [资源参数](integrations/INTEGRATION_RESOURCE_PARAMETER_DESIGN.md)、[授权 POC](integrations/NOTION_MCP_DINGTALK_USER_AUTH_POC.md) | [项目总览](../progress/PROJECT_STATUS.md)、[V2](../prd/v2/README.md) |
| 动态网页与联网 | [动态页面抓取](integrations/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md) | [联网查询节点](workflow/WORKFLOW_SEARCH_NODE.md) | [动态页面抓取](../progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md) |
| 超级智能体 RPA | [超级智能体 RPA](agent/SUPER_AGENT_RPA_ARCHITECTURE.md) | [RPA 产品规划](../prd/v2/11-super-agent-rpa.md)、[动态页面抓取](integrations/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md) | [动态页面抓取](../progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md) |
| 平台基础与运行治理 | [技术栈](platform/TECH_STACK_SELECTION.md)、[后端架构](platform/backend-architecture.md) | [日志](platform/LOGGING_ARCHITECTURE.md)、[SSE](platform/SSE_TRANSPORT.md)、[配置](platform/CONFIGURATION_STRATEGY.md) | [项目总览](../progress/PROJECT_STATUS.md) |
| 前端架构 | [前端架构指南](frontend/FRONTEND_ARCHITECTURE.md) | Feature-sliced 分层规则、Controller/API/Store 模式、重构结论、路由映射与结构债务 | [项目总览](../progress/PROJECT_STATUS.md) |

完整的产品—技术—进度一一对应关系见[总映射](../TECH_PROGRESS_MAP.md)。
