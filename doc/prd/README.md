# 千智产品文档总入口

> 文档版本 v2.1｜适用版本：跨版本｜状态：规范性产品入口｜更新时间：2026-12-13｜上级入口：[文档总入口](../README.md)

本目录只定义“做什么和如何验收”。技术实现统一进入[技术架构入口](../tech/README.md)，当前完成度统一进入[项目进度总览](../progress/PROJECT_STATUS.md)。

## 1. 产品层级

| 层级 | 主文件 | 职责 |
| :--- | :--- | :--- |
| 长期方向 | [产品方向总纲](PRODUCT_DIRECTION.md) | 产品定位、长期边界和远期演进 |
| 用户与演进 | [定位](../product/positioning.md) · [产品路线图](../product/roadmap.md) · [优先级](../product/.ompm/prioritization.json) | 任务、成果验收、持续托管及候选范围 |
| 当前批次 | [版本映射](../product/00-版本与需求映射.md) · [v3 排期](../product/v3-AgentOS-需求拆解与排期.md) | 批次归属、收口条件与验收项 |
| 模块基线 | [V2 产品规划](v2/README.md) | V2 目标、范围、模块和版本验收 |
| 历史基线 | [V1 产品规划](v1/README.md) | 已封板的 V1 产品事实 |
| 模块需求 | 下表各模块产品文件 | 用户问题、范围、规则和验收标准 |

## 2. V2 模块导航

| 大模块 | 产品主文件 | 技术主文件 | 状态入口 |
| :--- | :--- | :--- | :--- |
| 用户与工作区 | [V2 用户与工作区](v2/01-user-workspace.md) | [用户与权限](../tech/platform/USER_MANAGEMENT_REFERENCE.md) | [用户管理进度](../progress/USER_MANAGEMENT_PROGRESS.md) |
| Agent Core 与 Profile | [V2 总规划](v2/README.md#3-v2-产品架构) | [Agent 总体架构](../tech/agent/AGENT_ARCHITECTURE.md) | [项目总览](../progress/PROJECT_STATUS.md) |
| Agent 高码与工具链 | [高码开发](v2/09-agent-code-development.md) | [Agent Harness](../tech/agent/AGENT_HARNESS_ARCHITECTURE.md) | [LangChain 对齐进度](../progress/AGENT_UPSTREAM_ALIGNMENT_PROGRESS.md) |
| Agent 模型职责与验收 | [职责模型](v2/14-agent-model-policy-and-acceptance.md) | [Agent 总体架构](../tech/agent/AGENT_ARCHITECTURE.md) | [项目总览](../progress/PROJECT_STATUS.md) |
| 会话与附件体验 | [附件体验](v2/13-conversation-attachment-experience.md) | [会话系统](../tech/agent/CONVERSATION_SYSTEM.md) | [附件专项](../progress/AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) |
| 工作流 | [工作流生产化](v2/03-workflow-production.md) | [工作流执行引擎](../tech/workflow/WORKFLOW_EXECUTION_ENGINE.md) | [工作流进度](../progress/WORKFLOW_PRODUCTION_PROGRESS.md) |
| Knowledge / RAG | [V2 知识库与 RAG](v2/04-knowledge-rag.md) | [RAG 技术实现](../tech/knowledge/RAG_TECH_IMPLEMENTATION.md) | [RAG 进度](../progress/RAG_PROGRESS.md) |
| 文件资产 | [V2 文件资产](v2/05-file-assets.md) | [文件系统](../tech/platform/FILE_SYSTEM_IMPLEMENTATION.md) | [附件专项](../progress/AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) |
| 模型与配置 | [V2 模型与配置](v2/06-model-configuration.md) | [配置与密钥](../tech/platform/CONFIGURATION_STRATEGY.md) | [项目总览](../progress/PROJECT_STATUS.md) |
| 插件、Skill 与 MCP | [V2 插件与集成](v2/07-plugins-integrations.md) | [插件与集成](../tech/integrations/PLUGIN_INTEGRATION_ARCHITECTURE.md) | [项目总览](../progress/PROJECT_STATUS.md) |
| 联网与 Skill 可靠性 | [联网与 Skill](v2/10-web-and-skill-reliability.md) | [动态页面](../tech/integrations/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md)、[Skill Runner](../tech/skills/SKILL_RUNNER_ARCHITECTURE.md) | [动态页面进度](../progress/DYNAMIC_PAGE_CRAWLING_PROGRESS.md) |
| AI 影视生产（已关闭，2026-12-10，留档） | [AI 影视生产](v2/15-ai-video-production.md) | [配置与密钥](../tech/platform/CONFIGURATION_STRATEGY.md)、[工作流执行引擎](../tech/workflow/WORKFLOW_EXECUTION_ENGINE.md) | [AI 影视进度](../progress/AI_VIDEO_PRODUCTION_PROGRESS.md) |
| RPA | [RPA 产品规划](v2/11-super-agent-rpa.md) | [RPA 技术架构](../tech/agent/SUPER_AGENT_RPA_ARCHITECTURE.md) | [项目总览](../progress/PROJECT_STATUS.md) |
| 平台安全 | [平台安全](v2/12-platform-security.md) | [安全技术架构](../tech/platform/PLATFORM_SECURITY_ARCHITECTURE.md) | [项目总览](../progress/PROJECT_STATUS.md) |
| 生产治理 | [生产治理](v2/08-production-governance.md) | [后端架构](../tech/platform/backend-architecture.md) | [项目总览](../progress/PROJECT_STATUS.md) |
| Agent Harness 自我改进（RSI） | [Harness 自我改进](v2/16-agent-harness-self-improvement.md) | [提示词工程](../tech/agent/SYSTEM_PROMPT_ENGINEERING_ARCHITECTURE.md) | [项目总览](../progress/PROJECT_STATUS.md) |
| 常驻任务与事件触发 | [常驻与事件触发](v2/17-agent-continuous-operation.md) | [Agent 总体架构](../tech/agent/AGENT_ARCHITECTURE.md) | [项目总览](../progress/PROJECT_STATUS.md) |
| 内核稳定性与开源引入 | [V2 内核稳定性](v2/18-agent-runtime-stability.md) | [内核稳定性与开源引入路线](../tech/agent/AGENT_KERNEL_STABILITY_ROADMAP.md) | [LangChain 对齐进度](../progress/AGENT_UPSTREAM_ALIGNMENT_PROGRESS.md) |
| Agent Harness 对齐 | [V2 框架编排与 Harness 对齐](v2/19-framework-harness-alignment.md) | [Agent Harness](../tech/agent/AGENT_HARNESS_ARCHITECTURE.md)（待建） | [项目总览](../progress/PROJECT_STATUS.md) |
| 对话交互体验 | [V2 对话交互改版](v2/20-agent-chat-experience.md) | [对话交互改版技术方案](../tech/frontend/AGENT_CHAT_UX_REDESIGN.md) | [项目总览](../progress/PROJECT_STATUS.md) |

版本与小版本映射：[版本与需求映射](../product/00-版本与需求映射.md)（唯一事实源，每个发布版本登记覆盖需求号）。

完整一一对应关系见[全量对应矩阵](../TECH_PROGRESS_MAP.md)。

## 3. 产品文档写作边界

产品文档必须包含：目标用户、问题、目标、范围、不做什么、关键流程、业务规则、验收标准和对应技术入口。技术名词只用于建立边界，不展开代码结构、表结构、框架选型和实现步骤。

V1 文件只作为封板基线，不再承接 V2 新需求。V2 专项只维护本专项产品范围，不再重复总产品定位。
