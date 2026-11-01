# 千智 V2 产品规划

> 文档版本 2.0｜适用版本：V2｜状态：规范性版本入口｜更新时间：2026-11-01｜上级入口：[产品文档入口](../README.md)

## 1. 版本目标

V2 的目标是把 V1 已验证的主链建设成可扩展、可恢复、可审计和可交付的平台。Agent 架构以固定 Core 和灵活 Profile 为中心，同时补齐 Workflow、知识、连接器、安全和生产治理。

V2 不实现 AI OS、Managed VM、用户桌面 Edge Runtime 或通用 Computer Runtime；这些仅记录在[长期产品方向](../PRODUCT_DIRECTION.md#5-远期演进ai-os)。

## 2. 核心产品决策

1. 一个稳定 Core 服务超级智能体、专业 Agent、工作流内 Agent 和高码 Agent。
2. 场景差异通过 Profile、Skill、Tool、Memory、Policy 和 Workflow 组合表达。
3. Profile 不是固定工作流；它定义 Agent 在某类场景下的完整运行配置。
4. 简单请求不强制进入大型 Agent Loop；确定性任务优先使用 Workflow 或直接工具。
5. 所有执行形态共享权限、审批、状态、恢复、事件、Trace 和评测语义。
6. 企业生产流程采用确定性骨架和有边界的智能节点。

## 3. V2 产品架构

```text
Agent / Profile Definition
          │
          ▼
Profile：身份、指令、Skills、Tools、Memory、Policy、Strategy、Evaluation
          │
          ▼
Stable Agent Core
├── Execution Strategy：direct / react / plan-and-execute / workflow
├── Model 与 Tool 协议
├── State / Checkpoint / Resume
├── Permission / Approval
└── Event / Trace / Evaluation
```

技术职责和实现契约以[Agent 总体架构](../../tech/agent/AGENT_ARCHITECTURE.md)为准。

## 4. 模块范围与唯一入口

V2 PRD 固定使用连续编号。没有独立增量的模块完整继承 V1 基线，并在对应文件顶部注明继承范围；有增量的模块在同一编号文件中继续维护。

| 编号 | 模块 | V2 产品范围 | 技术入口 |
| :--- | :--- | :--- | :--- |
| 01 | [用户与工作区](01-user-workspace.md) | 继承 V1；增加企业组织、IAM、SSO/SCIM/MFA 和资源治理 | [用户与权限](../../tech/platform/USER_MANAGEMENT_REFERENCE.md) |
| 02 | [超级智能体与会话](02-agent-conversation.md) | 继承 V1；按固定 Core、灵活 Profile、统一生命周期演进 | [Agent 总体架构](../../tech/agent/AGENT_ARCHITECTURE.md) |
| 03 | [工作流生产化](03-workflow-production.md) | 版本、发布、事务、幂等、恢复和 Workflow-as-Tool | [工作流执行引擎](../../tech/workflow/WORKFLOW_EXECUTION_ENGINE.md) |
| 04 | [知识库与 RAG](04-knowledge-rag.md) | 继承 V1；增加规模、质量、权限、版本和数据治理 | [RAG 技术实现](../../tech/knowledge/RAG_TECH_IMPLEMENTATION.md) |
| 05 | [文件资产](05-file-assets.md) | 继承 V1；增加 DLP、扫描、权限继承和下载审计 | [文件系统](../../tech/platform/FILE_SYSTEM_IMPLEMENTATION.md) |
| 06 | [模型与配置](06-model-configuration.md) | 继承 V1；增加 Credentials、模型角色、配额、成本和降级 | [配置与密钥](../../tech/platform/CONFIGURATION_STRATEGY.md) |
| 07 | [插件、Skill 与 MCP](07-plugins-integrations.md) | 继承 V1；增加真实租户、资源授权、Webhook 和供应链治理 | [插件与集成](../../tech/integrations/PLUGIN_INTEGRATION_ARCHITECTURE.md) |
| 08 | [生产运行与治理](08-production-governance.md) | 队列、并发、取消、恢复、告警、SLO、灰度和回滚 | [后端架构](../../tech/platform/backend-architecture.md) |
| 09 | [Agent 高码与工具链](09-agent-code-development.md) | 复用 Harness 的定义、Package、CLI、Git 和受控扩展 | [Agent Harness](../../tech/agent/AGENT_HARNESS_ARCHITECTURE.md) |
| 10 | [联网与 Skill 可靠性](10-web-and-skill-reliability.md) | 获取可靠性、结构化错误、产物展示和固定回归 | [动态页面](../../tech/integrations/DYNAMIC_PAGE_CRAWLING_ARCHITECTURE.md)、[Skill Runner](../../tech/skills/SKILL_RUNNER_ARCHITECTURE.md) |
| 11 | [超级智能体 RPA](11-super-agent-rpa.md) | 受控 Browser RPA、登录接管、审批、回放和自愈 | [RPA 技术架构](../../tech/agent/SUPER_AGENT_RPA_ARCHITECTURE.md) |
| 12 | [平台整体安全](12-platform-security.md) | 隔离、凭据、权限、审计和生产安全门禁 | [安全技术架构](../../tech/platform/PLATFORM_SECURITY_ARCHITECTURE.md) |
| 13 | [会话附件体验](13-conversation-attachment-experience.md) | 多轮资源上下文、上传体验和恢复一致性 | [会话系统](../../tech/agent/CONVERSATION_SYSTEM.md) |
| 14 | [Agent 模型职责与验收](14-agent-model-policy-and-acceptance.md) | main/planner/executor/reviewer 和漏斗式验收 | [Agent 总体架构](../../tech/agent/AGENT_ARCHITECTURE.md) |
| 15 | [AI 影视生产（媒体生成）](15-ai-video-production.md) | 媒体生成模型类型、生成节点、媒体资产、用量配额与媒体质检 | [配置与密钥](../../tech/platform/CONFIGURATION_STRATEGY.md)、[工作流执行引擎](../../tech/workflow/WORKFLOW_EXECUTION_ENGINE.md) |
| 16 | [Agent Harness 自我改进](16-agent-harness-self-improvement.md) | 变体实验、明鉴评测闭环、半自动采纳与回滚、经验沉淀；内置子代理先行 | [提示词工程架构](../../tech/agent/SYSTEM_PROMPT_ENGINEERING_ARCHITECTURE.md)、[Agent Harness](../../tech/agent/AGENT_HARNESS_ARCHITECTURE.md) |

## 5. 版本验收原则

- 产品验收关注用户结果和业务规则；技术测试细节进入对应技术文档。
- 每个模块必须有唯一产品主文件、唯一技术主文件和唯一状态入口。
- “代码存在”不等于“产品完成”；必须同时满足产品验收和生产门禁。
- 新增能力不得绕过统一 Core、权限、审批、状态和 Trace。
- 远期 AI OS 能力不得计入 V2 完成度。

完整对应关系和进度入口见[全量对应矩阵](../../TECH_PROGRESS_MAP.md)。
