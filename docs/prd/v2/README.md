# 千智 V2 产品规划

> 文档版本 v2.0｜适用版本：V2｜状态：规范性版本入口｜更新时间：2026-11-01｜上级入口：[产品文档入口](../README.md)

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
7. **执行范式双轨制（产品定位规范）**：两条执行轨道面向不同企业形态，共享统一的权限、审批、状态、恢复、事件与评测语义（决策 5），互不越界——
   - **图范式（Workflow 轨道）**：服务强管控企业流程。确定性骨架、节点边界、审批与审计优先；执行路径由流程定义锁定，模型只在节点边界内出力。由工作流引擎（模块 03）承担。
   - **ReAct while + Harness 轨道（Agent Runtime）**：服务自由探索型工作任务。模型驱动的推理-行动循环（线性 while 步进：推理→行动→观察→再推理），harness 提供护栏（预算、审批、压缩、收尾否决、挂起恢复）而非硬编码流程。核心特性：**护栏不动，天花板随底层模型变强而自然抬升**——模型能力提升直接转化为任务完成质量，无需改流程定义。
   - 边界约束：Agent Runtime（模块 02）不做图编排（线性循环是有意决策，任意拓扑属过度供给）；工作流引擎不做自由探索（确定性是它的存在理由）。需要"流程中嵌智能"时由 Workflow 内 Agent 节点（决策 1）衔接两轨。
   - **执行模式矩阵（范式选型规范）**：主流四范式在千智的落点判定——

     | 范式 | 千智落点 | 轨道 | 判定 |
     |---|---|---|---|
     | 原生 while ReAct | `AgentLoop`（`execution_mode="react"`，默认） | Agent Runtime | 已落，主体资产 |
     | Planner-Executor | `execution_mode="plan_and_execute"` + RequiredPlanMiddleware（计划约束 + 证据校验 + 收尾否决） | Agent Runtime | 已落，同循环执行模式 |
     | 图编排 | 工作流引擎（模块 03） | Workflow | 已落（独立轨道） |
     | 链式 Chain | 工作流线性 pipeline / runtime 无工具单轮 | 两轨退化形态 | 不独立落地（退化形态，独立抽象即冗余） |

     选型纪律：**runtime 内禁止引入第二套调度范式**（图/Chain 进 runtime = 两套状态模型与恢复语义并存，冗余且互斥）；新范式诉求先对照本矩阵——覆盖不到的企业形态按模块级需求立项评审，不静默加塞。
   - **多 Agent = Actor 监督树（范式规范）**：supervisor + 专项子代理，子代理为独立 Actor（私有状态/工具集/预算，无共享可变状态），委派即工具调用（走同一审批/账本网关），并发受安全契约约束（只读可并行、副作用串行），子代理审批穿透投影到父级。该形态与主流收敛一致（Codex Subagents / Claude Code Task tool / OpenAI Agents API），机制细节见[多 Agent Actor 架构](../../tech/agent/MULTI_AGENT_ACTOR_ARCHITECTURE.md)。agent 间自由 handoff / 共享内存协作不在规范内（生产故障面），出现真实场景时按模块级需求评审。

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
| 02 | [超级智能体与会话](02-agent-conversation.md) | 继承 V1；按固定 Core、灵活 Profile、统一生命周期演进。v3.1 增量见 §10.2 单次文本成果验收 | [Agent 总体架构](../../tech/agent/AGENT_ARCHITECTURE.md) |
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
| 15 | [AI 影视生产（媒体生成）](15-ai-video-production.md)——**已关闭（2026-12-10 用户拍板作废；留档）** | 原定范围（未交付，不再演进）：媒体生成模型类型、生成节点、媒体资产、用量配额与媒体质检 | [配置与密钥](../../tech/platform/CONFIGURATION_STRATEGY.md)、[工作流执行引擎](../../tech/workflow/WORKFLOW_EXECUTION_ENGINE.md) |
| 16 | [Agent Harness 自我改进](16-agent-harness-self-improvement.md) | 变体实验、明鉴评测闭环、半自动采纳与回滚、经验沉淀；内置子代理先行 | [提示词工程架构](../../tech/agent/SYSTEM_PROMPT_ENGINEERING_ARCHITECTURE.md)、[Agent Harness](../../tech/agent/AGENT_HARNESS_ARCHITECTURE.md) |
| 17 | [常驻任务与事件触发](17-agent-continuous-operation.md) | 定时/Webhook/站内事件触发、有界执行（预算·幂等·熔断）、成本聚合与接管；不引入云电脑 | [Agent 总体架构](../../tech/agent/AGENT_ARCHITECTURE.md)、[生产运行与治理](08-production-governance.md)（技术主文件待建） |
| 18 | [Agent 内核稳定性与开源对齐](18-agent-runtime-stability.md) | 自研内核生产就绪证据：收口重基线（v2.7 部署前置门禁）、故障注入/长稳/观测、开源引入纪律（整件使用>移植做法>最小 vendor）；不做热插拔 loop、不承诺 exactly-once | [内核稳定性与开源引入路线](../../tech/agent/AGENT_KERNEL_STABILITY_ROADMAP.md) |
| 19 | [框架编排与 Harness 对齐](19-framework-harness-alignment.md) | 恢复引导、压缩口径对照、模型通道失败分类与退避重试；不改内核结构、不引入上游代码 | [Agent Harness](../../tech/agent/AGENT_HARNESS_ARCHITECTURE.md)（技术主文件待建） |
| 20 | [Agent 对话交互体验（改版）](20-agent-chat-experience.md) | 对话界面两期改版：一期消息流台账化+CSS 覆盖层消灭+dsh 规格令牌化（v2.9），二期右宽工作区/行内引用/暗色（单独排期）；不改功能语义 | [对话交互改版技术方案](../../tech/frontend/AGENT_CHAT_UX_REDESIGN.md) |

## 5. 版本验收原则

- 产品验收关注用户结果和业务规则；技术测试细节进入对应技术文档。
- 每个模块必须有唯一产品主文件、唯一技术主文件和唯一状态入口。
- “代码存在”不等于“产品完成”；必须同时满足产品验收和生产门禁。
- 新增能力不得绕过统一 Core、权限、审批、状态和 Trace。
- 远期 AI OS 能力不得计入 V2 完成度。

完整对应关系和进度入口见[全量对应矩阵](../../TECH_PROGRESS_MAP.md)。

## 6. 版本节奏与小版本同步

规则唯一定义处为 `omc/references/release-versioning.md`，本文件不复述，只声明千智的执行口径：

1. **双版本不可合并**：需求版本（`v1.0`、`v1.1`…，按需求新增/变更递增）与发布版本（`v2.4`、`v2.5`…，按可部署产物递增）各自独立，靠映射表关联。
2. **一个小版本 = 一个 tag = 一组已定级的 P0 需求**：小版本内不允许夹带未登记的 P1/P2 需求；临时插入的需求必须先升需求版本、登记映射表，再进代码。
3. **唯一映射表**：[版本与需求映射](../../product/00-版本与需求映射.md)，只追加不改历史行，回滚改状态列。
4. **tag 必须 annotated 且指向实际构建提交**，不允许为了让 tag 包含文档改动而挪到后续提交；不允许手写 git 中不存在的版本号构建。
5. **同分支唯一**：`v2.1`–`v2.3` 已在 v2 分支使用，后续顺延 `v2.4` 起；不得与 `mvp`、`v1` 等分支的 tag 号混用。
6. **PRD 状态行随版本走**：某模块需求进入开发时把状态改为"期 N 开发中（版本 vX.Y）"，该版本 tag 打完改为"期 N 已交付（vX.Y）"。
7. **镜像 tag 与发布版本一致**：自研镜像只用发布版本作 tag（`qianzhi-backend:v2.4`），不允许 `v1`/`latest` 浮动别名与分支名混用；生产 compose 无默认 tag，缺 tag 直接报错；`/health` 返回镜像内固化的版本号，部署后必须核对。
8. **v3 时代需求版本（2026-12-11 用户确认）**：v2 已封板，需求版本改用 `v3.x` 形态，v3 分支需求基线自 `v3.0` 起算，模块级需求新增 / 作废每次 +0.1；`v2.x` 需求版本线止于 v2.8，不再新增。口径登记见映射表。

每一期的需求都必须在本文件与模块文件中同时可见：模块文件定义"做什么与验收"，映射表定义"哪个版本交付、覆盖哪些需求号"。
