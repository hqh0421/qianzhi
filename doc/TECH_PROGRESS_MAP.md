# 产品、技术与进度全量对应矩阵

> 文档版本 3.0｜适用版本：跨版本｜状态：规范性映射｜更新时间：2026-09-07｜上级入口：[文档总入口](README.md)

本表为文档所有权的唯一登记处。每行只允许一个产品主入口、一个技术主架构和一个状态入口；补充文档必须从对应模块索引进入。

| 大模块 | 产品主入口 | 技术主架构 | 状态入口 | 主要补充文档 |
| :--- | :--- | :--- | :--- | :--- |
| 产品方向与版本 | [产品方向](prd/PRODUCT_DIRECTION.md)、[V2](prd/v2/README.md) | [技术总入口](tech/README.md) | [项目总览](progress/PROJECT_STATUS.md) | [V1 基线](prd/v1/README.md) |
| Agent Core 与 Profile | [V2 Agent 范围](prd/v2/README.md#3-v2-产品架构) | [Agent 总体架构](tech/agent/AGENT_ARCHITECTURE.md) | [项目总览](progress/PROJECT_STATUS.md) | [Agent 模块索引](tech/agent/README.md) |
| Agent 高码与工具链 | [高码开发](prd/v2/09-agent-code-development.md) | [Agent Harness](tech/agent/AGENT_HARNESS_ARCHITECTURE.md) | [LangChain 对齐](progress/AGENT_UPSTREAM_ALIGNMENT_PROGRESS.md) | [三层架构](tech/agent/AGENT_THREE_LAYER_ARCHITECTURE.md) |
| Agent 模型职责与验收 | [职责模型](prd/v2/14-agent-model-policy-and-acceptance.md) | [Agent 总体架构](tech/agent/AGENT_ARCHITECTURE.md) | [项目总览](progress/PROJECT_STATUS.md) | [Prompt 工程](tech/agent/SYSTEM_PROMPT_ENGINEERING_ARCHITECTURE.md) |
| 会话与附件 | [附件体验](prd/v2/13-conversation-attachment-experience.md) | [会话系统](tech/agent/CONVERSATION_SYSTEM.md) | [附件 QA](progress/AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) | [SSE](tech/platform/SSE_TRANSPORT.md) |
| 工作流 | [工作流生产化](prd/v2/03-workflow-production.md) | [工作流执行引擎](tech/workflow/WORKFLOW_EXECUTION_ENGINE.md) | [工作流进度](progress/WORKFLOW_PRODUCTION_PROGRESS.md) | [Workflow 模块索引](tech/workflow/README.md) |
| Workflow-as-Tool | [工作流生产化](prd/v2/03-workflow-production.md) | [Workflow-as-Tool](tech/workflow/WORKFLOW_AS_TOOL_ARCHITECTURE.md) | [工作流进度](progress/WORKFLOW_PRODUCTION_PROGRESS.md) | [节点契约](tech/workflow/WORKFLOW_NODE_INPUT_CONTRACT.md) |
| Knowledge / RAG | [V2 产品基线](prd/v2/04-knowledge-rag.md) | [RAG 技术实现](tech/knowledge/RAG_TECH_IMPLEMENTATION.md) | [RAG 进度](progress/RAG_PROGRESS.md) | [Graph RAG](tech/knowledge/GRAPH_RAG_KNOWLEDGE_GRAPH_ARCHITECTURE.md) |
| 文件与附件存储 | [V2 产品基线](prd/v2/05-file-assets.md) | [文件系统](tech/platform/FILE_SYSTEM_IMPLEMENTATION.md) | [附件 QA](progress/AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) | [平台模块索引](tech/platform/README.md) |
| 模型与配置 | [V2 模型与配置](prd/v2/06-model-configuration.md) | [配置与密钥](tech/platform/CONFIGURATION_STRATEGY.md) | [项目总览](progress/PROJECT_STATUS.md) | [技术栈](tech/platform/TECH_STACK_SELECTION.md) |
| 联网与动态页面 | [联网与 Skill](prd/v2/10-web-and-skill-reliability.md) | [动态页面](tech/integrations/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md) | [动态页面进度](progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md) | [搜索节点](tech/workflow/WORKFLOW_SEARCH_NODE.md) |
| Skills | [联网与 Skill](prd/v2/10-web-and-skill-reliability.md) | [Skill Runner](tech/skills/SKILL_RUNNER_ARCHITECTURE.md) | [项目总览](progress/PROJECT_STATUS.md) | [内置 Skills](tech/skills/BUILTIN_SKILLS_ARCHITECTURE.md) |
| Browser RPA | [RPA 产品规划](prd/v2/11-super-agent-rpa.md) | [RPA 技术架构](tech/agent/SUPER_AGENT_RPA_ARCHITECTURE.md) | [项目总览](progress/PROJECT_STATUS.md) | [动态页面进度](progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md) |
| 插件、MCP 与工具 | [V2 产品基线](prd/v2/07-plugins-integrations.md) | [插件与集成](tech/integrations/PLUGIN_INTEGRATION_ARCHITECTURE.md) | [项目总览](progress/PROJECT_STATUS.md) | [Integrations 索引](tech/integrations/README.md) |
| SaaS 连接器与市场 | [V2 总规划](prd/v2/README.md#4-模块范围与唯一入口) | [SaaS 连接器](tech/integrations/SAAS_CONNECTOR_ARCHITECTURE.md) | [项目总览](progress/PROJECT_STATUS.md) | [第三方市场](tech/integrations/THIRD_PARTY_APP_MARKETPLACE.md) |
| 用户、工作区与权限 | [V2 用户与工作区](prd/v2/01-user-workspace.md) | [用户与权限](tech/platform/USER_MANAGEMENT_REFERENCE.md) | [用户管理进度](progress/USER_MANAGEMENT_PROGRESS.md) | [跨版本用户管理](prd/USER_MANAGEMENT.md) |
| 平台安全 | [安全产品规划](prd/v2/12-platform-security.md) | [安全技术架构](tech/platform/PLATFORM_SECURITY_ARCHITECTURE.md) | [项目总览](progress/PROJECT_STATUS.md) | [配置与密钥](tech/platform/CONFIGURATION_STRATEGY.md) |
| 生产治理与后端 | [生产治理](prd/v2/08-production-governance.md) | [后端架构](tech/platform/backend-architecture.md) | [项目总览](progress/PROJECT_STATUS.md) | [日志](tech/platform/LOGGING_ARCHITECTURE.md)、[技术栈](tech/platform/TECH_STACK_SELECTION.md) |
| 前端 | [V2 总规划](prd/v2/README.md) | [前端架构](tech/frontend/FRONTEND_ARCHITECTURE.md) | [项目总览](progress/PROJECT_STATUS.md) | [Frontend 索引](tech/frontend/README.md) |
| Mock 与演示 | [Mock 演示中心](prd/MOCK_DEMO_CENTER.md) | [后端架构](tech/platform/backend-architecture.md) | [项目总览](progress/PROJECT_STATUS.md) | `mock-server/README.md` |
| AI 影视生产（媒体生成；已关闭 2026-12-10，留档） | [AI 影视生产](prd/v2/15-ai-video-production.md) | [配置与密钥](tech/platform/CONFIGURATION_STRATEGY.md)、[工作流执行引擎](tech/workflow/WORKFLOW_EXECUTION_ENGINE.md)（期二开工前立增量技术主文件） | [AI 影视进度](progress/AI_VIDEO_PRODUCTION_PROGRESS.md) | 无（技术主文件待建） |
| Agent Harness 自我改进（RSI） | [Harness 自我改进](prd/v2/16-agent-harness-self-improvement.md) | [提示词工程架构](tech/agent/SYSTEM_PROMPT_ENGINEERING_ARCHITECTURE.md)、[Agent Harness](tech/agent/AGENT_HARNESS_ARCHITECTURE.md)、[明鉴评测对接](tech/agent/MINGJIAN_EVAL_INTEGRATION.md) | [项目总览](progress/PROJECT_STATUS.md) | 明鉴 `QIANZHI_HARNESS_RSI_DESIGN_V1` |
| 常驻任务与事件触发 | [常驻与事件触发](prd/v2/17-agent-continuous-operation.md) | [Agent 总体架构](tech/agent/AGENT_ARCHITECTURE.md)、[生产治理](prd/v2/08-production-governance.md)（技术主文件待建） | [项目总览](progress/PROJECT_STATUS.md) | 无（技术主文件待建） |
| 版本与需求映射 | 无（工程治理文件） | 无 | [版本映射](product/00-版本与需求映射.md) | `omc/references/release-versioning.md` |

## 收口规则

1. 产品主入口定义需求和验收，技术主架构定义实现边界，状态入口记录完成度。
2. 一个文件同时出现大量产品需求、代码实现和进度流水时，应按本表拆回三个所有者。
3. 参考研究只在主文件中保留结论和链接，不复制研究过程。
4. 专项完成后删除进度流水前，必须把稳定产品结论和技术约束回写对应主文件。
5. AI OS 只登记在长期产品方向，不创建 V2 技术实施或进度项。
