# Agent 平台竞品追踪（2026-Q4）

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 研究资料（决策输入，非产品承诺）｜更新时间 2026-11-27｜上级入口 [文档总入口](../../README.md)

调研窗口：2026-09 至 2026-11-27｜地域权重：海外为主、国内为辅｜调研日期：2026-11-27

前序材料：[RPA 浏览器智能体方案调研](rpa-browser-agents-2026-09-01.md)（执行器选型，仍然有效，本文不重复）。

## 结论摘要

这个季度头部厂商的动向与千智既有路线**高度同向**，三条最重要的外部验证：

1. **可视化画布作为核心卖点被 OpenAI 公开证伪**：OpenAI 于 2026-11-30 关停 Agent Builder，官方推荐的替代是 Agents SDK（写代码）或聊天里建 Agent。加上国内扣子企业版下线、元器停服、秒哒被收编，"低代码画布"在国内外同时退潮。千智"画布只作确定性编排的编辑界面、不作卖点"的决策不需要调整。
2. **Skill 包成为跨厂商能力交换的事实标准**：Agent Skills 开放标准已被 46 个客户端采纳，并于 2026-10-22 捐入 Linux 基金会。千智的 SKILL.md 包格式与之同源，但尚未声明对齐——这是成本最低的一步棋。
3. **"每个 Agent 可识别、可授权、可审计、可关停"成为企业平台的一致基线**，评测/观测/安全扫描从加分项变成准入门槛。

同时暴露出千智相对行业基线的**三个真实缺口**（均已对照代码核实）：

- **可迁移包零实现**：产品方向把"可迁移"列为四大差异化之一，但代码中没有 Agent Package 的导出/导入。而 Dify 的 `.ifpkg`、微软的 Git 化交付都在往这走，且国内平台退场潮里"资源导不出"正是客户最痛的点。
- **MCP 客户端落后一个协议大版本**：声明 `2025-11-25`，最新稳定版 `2026-07-28` 已删除握手、改为每请求携带版本，并新增直接服务于缓存命中率的确定性排序与 `ttlMs`。
- **Agent 跑不进企业 IM**：飞书/钉钉/企微在千智只是出站 Connector，没有入站事件通道；而国内所有平台都已把"发布到 IM"当默认分发形态。

采纳与不做的完整清单见 §4，逐项排期见 §5。

## 1. 筛选标尺

沿用[产品方向总纲 §1.1](../../prd/PRODUCT_DIRECTION.md) 的判断标准，每条候选项逐条自问：

> 这是在补**执行质量 / 成本效率 / 可迁移 / 行业深度**，还是在补一个人人都有、模型一升级就作废的配置界面？

并叠加两条既有纪律：

- **总纲 §1.1 / §1.2 的"明确不做"**：不以画布为核心卖点、不做个人通用 Agent 全能入口、不做个人云电脑/通用 Computer Runtime。
- **回流排期的"v2 已有更优设计就不要"**（见 [EDU_V1_BACKFLOW_SCHEDULE §0.5](../../progress/EDU_V1_BACKFLOW_SCHEDULE.md)）：竞品有的能力，若千智已有等价或更优实现，不列为例行项，只在确有差距时登记。

每条结论标注千智现状，取自代码与文档核对而非印象：

| 标记 | 含义 |
| :--- | :--- |
| 已有 | 千智已实现且无差距 |
| 部分 | 已有基础，存在明确差距 |
| 缺失 | 未实现 |
| 相斥 | 与"明确不做"冲突 |

## 2. 海外竞品（主）

置信度：**高** = 官方文档 / release notes / 规范原文；**中** = 官方博客或有多个二手来源；**低** = 单一二手来源。标注"未经官方来源确认"的条目只作线索，不作为结论依据。

### 2.1 总览

| 厂商 | 窗口内最重要的事 | 方向信号 | 对千智的价值 |
| :--- | :--- | :--- | :--- |
| OpenAI | 关停 Agent Builder、Evals 平台、Assistants API、自定义 GPT、Atlas 浏览器 | 平台型半成品全面退位，收敛到 ChatGPT Work + Codex + Plugins | **最高**：画布与独立评测的反面教材 |
| Anthropic | Agent Skills 捐入基金会；Claude Code 补齐 workflows、teams、权限分层、插件评测 | 从"标准所有者"转为"中立治理维护者"；执行安全做成强制层而非提示词 | **高**：审批分层、评测随资源交付 |
| Dify | 1.18→1.20：可移植应用包 `.ifpkg`、Agent 选路、HITL 审批进 IM、OTel 导出、恶意软件扫描 | 画布仍在但增量全押 Agent 化与交付物 | **最高**：与千智路线最接近的可对照实现 |
| n8n | Agent 成为一级资源（版本/发布/归档/持久调用）；Workflow Reviews、Promotions | 从工作流画布公司重构为 Agent 平台公司 | **高**：企业治理三件套的最完整开源参照 |
| LangChain | LangSmith 围绕 Agent 重建：Fleet、Tool Gateway、Agent Server | 从框架公司转型企业 Agent 治理平台 | 中高：工具网关的产品定义 |
| Manus | 2.0：自研 harness、事件触发 Automations、Cloud Computer | 执行经济学成为卖点；个人创作权重上升 | 中：事件触发交互、"批准后写回" |
| Microsoft | Agent 365 强化 Agent 身份与风险控制；Foundry 支持外部 Agent 注册 | 治理/身份作为第一卖点；交付 Git 化 | 中高：Agent 级身份与台账 |
| Google | 单一通用工作 Agent + 动态子代理（带独立身份与配额）；ADK 2.0 | 多智能体做成运行时概念而非编排图 | 中：与统一超级智能体叙事吻合 |
| Salesforce | long-horizon agents、Agent Optimizer、全渠道语音 | 从客服对话扩展到长时程 + 上线后调优 | 中：评测闭环产品化 |

### 2.2 OpenAI

已验证事实：

- [2026-11-30] Agent Builder 关停，官方替代为 Agents SDK 或 ChatGPT Workspace Agents，ChatKit 保留（[Deprecations](https://developers.openai.com/api/docs/deprecations)，高）
- [2026-11-30] Evals dashboard / API / graders 转只读，官方建议迁移到 Promptfoo（同上，高）
- [2026-08-26] Assistants API 关停，替代为 Responses API + Conversations API（同上，高）
- [2026-09-11 → 12-11] Custom GPT 退役：10-26 停止创建、12-11 标准退役；官方指引新可复用工作流用 Plugin Creator（[Enterprise release notes](https://help.openai.com/en/articles/10128477-chatgpt-enterprise-and-edu-release-notes)，高）
- [2026-08-09] Atlas 浏览器停止服务，官方原话将浏览器 Agent 能力并入 ChatGPT 与 Codex（同上，高）
- [2026-09-29] Codex Cloud for Enterprise：团队任务按日程或触发器共享周期性工作，走管理员批准的公司工具连接；@ChatGPT 进 Slack 与 Microsoft Teams（同上，高）
- [2026-11-04] Dots GA：可跨对话持续处理任务的常驻个人 Agent，管理员可控制用量与删除（同上，高）
- [2026-08-25] webhook 触发任务：Gmail / Slack / GitHub 事件触发 ChatGPT 任务（同上，高）

判断：OpenAI 用一年时间关掉了"可视化建 Agent""独立评测平台""浏览器产品"三件事。它没有否定这些能力，而是否定了它们**作为独立产品**的形态——能力被收进了一个核心执行结构里。

### 2.3 Anthropic

已验证事实：

- [2026-10-22] Agent Skills 捐赠给 Linux 基金会 Agentic AI Foundation；官方称 70+ 平台集成、累计发布 100 万个 Skills、安装近 2.8 亿次；路线图为版本化发布、正式提案流程、技能安装安全指引（[官方公告](https://www.anthropic.com/news/donating-agent-skills-to-the-agentic-ai-foundation)，高）
- [2026-07-28] MCP 规范最新稳定版（详见 §3.1）
- Claude Code 近 3 个月约 65 个版本（2.1.259→2.1.332），主要新增（[CHANGELOG](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md)，高）：
  - 权限分层：`denyInsteadOfPrompting`；`tool.check` 钩子支持 `decider: "person"`（只有人工对话框能批准）与 `ceiling`（组织级审批要求）；`claude_code.safety_event` 记录每条被拦截的工具调用
  - `claude plugin eval`：对插件跑评测套件，输出可复现的 JSON + HTML 评分报告
  - Skills 与 MCP 融合：MCP server 可直接提供 Skills；`PreSkillShellCommand` 钩子在 Skill 加载时拦截内联 shell 命令
  - Workflow 与 agent teams 成为原生能力；Managed Agents 支持自托管许可

判断：Anthropic 把"执行安全"做成了**分层的强制机制**——哪些必须人批、组织能设什么上限、每次拦截都留痕，而不是写在提示词里。这与千智"权限审批由平台强制、不隐藏在 Prompt 中"的原则一致，是“可信执行”目前最完整的公开样本。

### 2.4 Dify

已验证事实（[GitHub Releases](https://github.com/langgenius/dify/releases)，逐版本原文，高）：

- [2026-10-23] v1.18.0：**Output Routes**（Agent 决定工作流下一分支）；**`.ifpkg` 可移植应用包**（一个包带走 App + 内联 Agent + Skills + 文件，导入时在目标工作区重建资源并重映射引用）；`difyctl` CLI + OpenAPI 操作目录；Agent Knowledge Base（Beta）
- [2026-11-04] v1.19.0：嵌套工作流追踪输出到外部观测工具（子步骤挂在调用方 Tool span 之下）；**Workflow Tools 随应用包一起走**（含传递依赖，默认上限 20 个）；Skill 导入导出硬化
- [2026-11-18] v1.20.0：**New HITL**——人工审批送进 Slack、飞书、Teams、钉钉、企业微信，带身份校验的审批表单与送达记录；trace 导出到任意 OpenTelemetry collector；知识库上传文件恶意软件扫描；个人访问令牌调 OpenAPI
- [2026-09-10] v1.17.1：知识库 API Key 可绑定到单个知识库

判断：Dify 是头部厂商里唯一把"离线交付"当卖点做实的——包语义（内联 Agent、Skills、工具流、传递依赖、引用重映射）是千智可迁移包最完整的开源参照。它的 New HITL 把审批做成了**企业消息基础设施**而非聊天内的按钮，这一点对教育行业尤其相关。

### 2.5 n8n

已验证事实（[GitHub Releases](https://github.com/n8n-io/n8n/releases)，高）：

- [2026-10-27 → 11-26] 3.0 beta 起，Agent 成为一等资源：版本历史 + 发布时间线、已发布版本与草稿独立、归档、发布端点进公共 API、持久化 Agent 调用、Agent 执行 Prometheus 指标
- 持久化人工复核（durable Human review）：Agent 工具审批可跨人、跨渠道路由
- 企业治理：**Workflow Reviews**（实例级与项目级强制评审）、**Promotions**（多环境晋升，预览—批准—应用三段式）、凭据治理
- [2026-10-27] 3.0 Migration Report：v2→v3 破坏性变更的迁移检查报告

判断：n8n 用三个月把 Agent 资源模型补齐，清单（版本—发布—审计—台账）与千智的资源模型几乎一一对应，可直接当功能基线。它的 Migration Report 提醒：破坏性升级时"可执行的迁移报告"比文档更能留住自托管客户。

### 2.6 LangChain / LangSmith

已验证事实（[官方博客](https://www.langchain.com/blog/)，高）：

- [2026-11-16] LangSmith 围绕 Agent 重建：Observability / Evaluation / Agent Runtime / Sandboxes / **Fleet（全公司 Agent 台账）** / Agent Governance / Agent Improvement Engine
- [2026-11-19] **Tool Gateway 公测**：统一处理每次 Agent 工具调用的凭据、执行身份、访问控制，全程 trace 与审计
- [2026-11-25] 通过 ISO/IEC 42001 认证
- [2026-11-13] $300M Series C，估值 $3B

判断：LangChain 从框架公司转向企业 Agent 治理平台。Tool Gateway 的产品定义——凭据、以谁的身份执行、按 Agent 的工具白名单、全量审计——是千智"Connector + 可信执行"对外表达的好模板。

### 2.7 Manus、Microsoft、Google、Salesforce

- **Manus**（[官方博客](https://manus.im/blog)，高；日期精确到月，中）：2.0 换自研 harness，官方自报 token −23.2%、任务时间 −28.2%、成本 −32%（自报数据，无第三方验证）；Automations 从"仅定时"升级为"连接服务内事件触发"；Cloud Computer 为常驻云机。判断：Cascade 用三指标公开汇报 harness 收益是"成本效率"对外沟通的好范式；Cloud Computer 与 Video Editor / Game Dev 属个人创作与云电脑方向，与千智"明确不做"相斥。
- **Microsoft**（Ignite 2026，2026-11-17~20，[Book of News](https://news.microsoft.com/events/ignite/2026/book-of-news)，中）：Agent 365 强化 Agent 级身份与风险控制，可限制高风险 Agent；Foundry 支持外部 Agent 注册用于 tracing；Copilot harness 可经 A2A 接入第三方 Agent（[Learn](https://learn.microsoft.com/en-us/microsoft-copilot-studio/computer-use)，高）。判断：把 Agent 交付做成"本地文件 + Git 版本 + CLI 发布"，与可迁移包同向。
- **Google**（Gemini at Work，2026-10-08，中）：单一通用工作 Agent，可动态生成子代理，子代理拥有自己的身份与配额；ADK 2.0 的 graph workflows 保留确定性工作流。判断：与"统一超级智能体 + 可复用资源"结构吻合。
- **Salesforce**（Dreamforce 2026，2026-09-28，中）：long-horizon agents、Agent Optimizer（上线后持续评测调优）、全渠道语音。判断：Agent Optimizer 把"上线后优化"做成了产品模块，与评测闭环同向。

## 3. 开放协议与标准

窗口内最重要的事实是协议栈**分层定型并统一托管**：MCP（工具/上下文）、A2A（Agent 互联）、AG-UI（前端交互）、Agent Skills（能力包）四层各有稳定规范，且 MCP、A2A、Agent Skills 已同属 Linux 基金会 AAIF。"选边站"的风险大幅下降。

### 3.1 MCP：2026-07-28 版是一次企业部署形态优先的重构

已验证事实（[发布页](https://github.com/modelcontextprotocol/modelcontextprotocol/releases) 与 [changelog 原文](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2026-07-28/changelog.mdx)，高）：

- **删除协议级 session 与 `Mcp-Session-Id`**；列表端点不再随连接变化（SEP-2567）
- **MCP 无状态化**：删除 `initialize` / `notifications/initialized` 握手；每个请求在 `_meta` 携带协议版本与客户端能力；版本不匹配返回 `UnsupportedProtocolVersionError`（SEP-2575）
- **新增 `server/discover`**：服务端必须实现，用于声明支持的版本、能力与身份
- **MRTR（多轮请求）**取代服务器主动发起请求的旧模式（`elicitation/create` 等）：服务端返回 `InputRequiredResult`，客户端带着补充信息重试原请求；所有结果新增必填 `resultType`（SEP-2322）
- **列表结果必须带 `ttlMs` 与 `cacheScope`**；`tools/list` 应确定性排序——规范原文明确目的是**让客户端缓存并提升 LLM prompt cache 命中率**（SEP-2549）
- **弃用 Roots、Sampling、Logging** 三个特性，并首次启用"最少 12 个月弃用窗口 + 弃用特性注册表"的生命周期政策（SEP-2577 / SEP-2596）
- 授权：弃用 OAuth 动态客户端注册（RFC 7591），改推 Client ID Metadata Documents（仍保留以兼容）；客户端必须校验授权响应的 `iss`（RFC 9207）
- 长任务移出核心成为官方扩展 `io.modelcontextprotocol/tasks`（SEP-2663）

窗口内的扩展进展：

- [2026-09-13] Skills 扩展 SEP-2640 进入 Final（`io.modelcontextprotocol/skills`，Beta）
- [2026-10-05] Events 扩展 SEP-3415 Final：订阅上游系统事件，支持 poll / push / webhook，明确"事件负载是不可信数据"
- [2026-09 ~ 11] MCP Apps v2.0→v2.1：MCP 服务端交付内嵌交互 UI，在 Claude、ChatGPT 等客户端内渲染
- [2026-10-23 ~ 11-23] Registry 生产版密集发布：开启恶意软件扫描与用量采集

### 3.2 Agent Skills 开放标准

已验证事实（[agentskills/agentskills](https://github.com/agentskills/agentskills)，高）：

- Skill = 一个目录，必填 `SKILL.md`（frontmatter 至少 `name`、`description`）+ 可选 `scripts/`、`references/`、`assets/`
- 三级渐进披露：启动只读元数据 → 命中任务时读全文 → 执行时按需加载脚本
- [2026-10-22] 捐入 Linux 基金会 AAIF（仓库 2026-11-04 出现治理文件提交）
- 官方 Client Showcase 列出 46 个客户端，含 ChatGPT & Codex、Claude、Cursor、Gemini CLI、GitHub Copilot、VS Code 等

### 3.3 AG-UI 与 A2A

- **AG-UI**（Agent↔前端交互）：1.0 稳定规范于 2026-09-30 宣布（[官方博客](https://www.copilotkit.ai/blog/ag-ui-1.0)，中）；事件分为 Lifecycle / Text Message / Tool Call / State / Activity / Reasoning / Subagent 等类别；LangGraph、Claude Agent SDK、Google ADK、OpenAI Agents 均有官方适配器，Microsoft Agent Framework 文档已集成（高）。
- **A2A**（Agent 互联）：v1.0.0（2026-03-12）、v1.0.1（2026-05-28），此后无新协议版本；2026-08-17 加入 AAIF。窗口内主要是生态与工具链，无破坏性变更。

判断：千智不需要自研跨厂商互联协议。AG-UI 的事件契约（尤其 State / Tool / Step 的划分与 Subagent 事件）可作为千智前端事件模型的对照参考，是否暴露兼容端点取决于实际需要，不作为例行项。

## 4. 国内竞品（辅）

### 4.1 格局：低代码平台退场后需求流向哪里

已验证事实：

- [2026-10-29] 扣子企业版下线公告：企业标准版/旗舰版 11-30 起暂停新客购买，旧版套餐 12-31 全面下线；**"对话、记忆、文件、低代码工作流等资源的导出与备份将在后续公告中明确"**——截至今日导出方案仍未落地（[官方公告](https://docs.coze.cn/enterprise-plan-discontinuation-notice)，高）。开源版 Coze Studio 最新 release 停在 2026-02-05（高）
- 腾讯元器 2026-11-09 停止服务，官方善后方案为迁移至腾讯云智能体开发平台 ADP（多源，中）
- 百度秒哒并入"百度搭子"，降级为其中一个工作台（界面新闻，中）
- 腾讯 QClaw 2026-12-24 停止运营（多源，中高）
- IDC 口径 2025 年中国智能体开发平台公有云市场总规模约 2.5 亿元（36kr 引 IDC，中）——"平台"叙事的规模远小于声量

判断：需求没有消失，而是流向四个方向——大厂的统一智能体入口、开源可私有化平台、企业 IM 原生 Agent、行业整包与 ISV 渠道。**跨平台可迁移标准仍是空白**：各家停服公告给的都是"迁到我家"的指引，不是"导出包"。这对千智的"可迁移"定位是真实的窗口。

### 4.2 与千智最直接相关的国内平台

- **Dify / FastGPT / RagFlow**（[GitHub Releases](https://github.com/langgenius/dify/releases)，高）：退潮期恰是开源平台最活跃的季度。FastGPT 窗口内把力气花在权限快照、索引三态、Agent 沙盒配额、企微 SSO 这类私有化交付的硬骨头上；RagFlow v1.0.0（2026-11-06）整个系统用 Go 重写，镜像缩小约 10 倍，但**升级不可逆且迁移脚本依赖严格版本顺序**。
- **腾讯云 ADP**（[产品动态](https://cloud.tencent.com/document/product/1759/104191)，高）：国内最接近千智定位的对手。[2026-09] **调优准则**（基于评测结果与调试反馈自动生成准则）、**记忆库**（按终端用户维度查看/编辑/删除/导入导出）、时效性检索；[2026-08] **PU 限额**（按用户/空间/应用/模型四维）；[2026-10] ADP CLI、上下文自动清空、企微群聊共享上下文。其[教育智能体平台](https://adp.tencent.com/solutions/edu)已把"超级智能体 + 智能体广场 + 赛事中心"打成整包。
- **阿里百炼**（[官方 changelog](https://help.aliyun.com/zh/model-studio/application-release-notes)，高）：[2026-09-17] Memory Store 记忆库（支持查询与擦除）；[2026-09-18] Security 安全模块（发现—拦截—审计）；[2026-11-25] decision-model 结构化决策模型（官方场景含智能体路由、结果校验）；[2026-11-08] Managed Agent 沙箱持久化。
- **华为云 AgentArts**（官方，高）："全链路可观测 + 开箱评估器 + 托管运行时"；[2026-11-24] 伙伴开放计划，特定伙伴可获智能体源代码授权。
- **企业 IM**：企微智能机器人提供官方长连接 API（无需公网 IP）；飞书"豆包工作伙伴"支持主动工作与常驻联系人；千问办公把钉钉消息/审批/待办做成事件触发器（均为官方来源，高）。各家 API 形态正在趋同。

### 4.3 行业与政策：教育

已验证事实（[教育部等五部门《"人工智能+教育"行动计划》](http://www.moe.gov.cn/srcsite/A16/s3342/202604/t20260410_1433240.html)原文，高）：

- 第（十一）条："**建立智能应用能力评估体系，遴选面向不同教育角色、不同应用场景的教育智能体，择优上线国家平台**"；布局国家人工智能（教育）应用中试基地
- 第（十六）条："深化建立教育大模型安全审核机制……建立人工智能教育应用的安全测评标准……健全人工智能评估备案、技术监测、风险预警、应急响应机制"
- 第（十四）条："支持鼓励通过购买服务等方式创新投入模式"

判断：教育智能体进入"官方遴选上国家平台"的阶段。遴选要求的三件事——能力评估、安全审核、评估备案——恰好落在千智"评测闭环 + 可信执行"的路线上。这意味着千智教育线的验收标准不只是"功能可用"，而应包含"能通过官方遴选"。

### 4.4 国内特有、海外没有的东西

1. **企业 IM 是 Agent 的国土，不是渠道**：Agent 被做成常驻联系人、能被消息/审批/待办事件唤起。含义：IM 集成要做到"事件驱动 + 主动触达"层级，且三端形态已趋同，可抽象为统一 Connector 层。
2. **私有化交付的"License + 客户自有 IaaS 自助部署"**：含义是订阅期内持续版本更新与升级迁移安全必须内置（RagFlow 1.0 的不可逆升级是警示）。
3. **采购与计费的"席位 + 跨产品通用资源点 + 管理员限额"**：国内企业客户已被教育出这个预期。
4. **政务/教育采购 = 遴选目录 + 安全备案 + 中试基地对接**。
5. **评测、审计、可观测被写进招标话术**，金融机构则直接封堵外部 Agent（[安全内参](https://www.secrss.com/articles/95686)，中）。

## 5. 采纳与不做

### 5.1 采纳（按优先级）

每条给出：千智现状（代码核对）→ 差距 → 落点模块 → 已登记窗口。窗口与需求编号以[版本与需求映射](../../product/00-版本与需求映射.md)为准（需求版本 v2.6，2026-11-27 生效）。

| # | 能力 | 千智现状 | 差距与依据 | 落点 | 窗口 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| A1 | **可迁移应用包** | 缺失 | 方向文档的四大差异化之一，代码零实现。参照 Dify `.ifpkg` 包语义（Agent + Skills + 工具流 + 传递依赖 + 引用重映射）；国内平台退场潮里"资源导不出"是客户最痛点 | 待拍板（见 §5.3） | 待拍板 |
| A2 | **MCP 客户端对齐 2026-07-28** | 部分（声明 2025-11-25） | 握手已被删除；未读 `resultType` 遇需补充输入的服务端会卡死；未用 `ttlMs` 与确定性排序——规范原文明确用于提升 prompt cache 命中率，直接关系成本 | 07/FR-V2-1 | v2.9.3 |
| A3 | **Skill 包对齐开放标准并声明兼容** | 已有（格式同源） | 只差声明与字段对齐（`allowed-tools` 等可选键、渐进披露约束）。46 个客户端的生态是低成本的可迁移筹码 | 07/FR-V2-2 | v2.9.3 |
| A4 | **审批的组织级上限** | 部分 | 已有强制审批层（lifecycle 需求、工具 `requires_approval`、集成写操作在 `full_access` 之前生效），但 `full_access` 对其余工具一刀切放行，没有"管理员设上限、任何人都不能免批"的机制。参照 Claude Code `ceiling` + `decider: person` | 12/4.1c | v3.2 |
| A5 | **评测随资源交付** | 部分 | RSI 闭环已有，但评测绑定在 harness 优化上，未成为 Agent / Skill 资源自带的可复现评测套件。参照 `claude plugin eval`。同时教育遴选要求"能力评估"，这是准入条件 | 16/FR-22 | v3.2 |
| A6 | **审批送达企业 IM** | 缺失 | 审批目前只在千智界面内。教育行业的家校/教研审批天然在 IM 里发生。参照 Dify New HITL（带身份校验的审批表单 + 送达记录） | 07/FR-V2-3（与 A4 配套） | v3.2 |
| A7 | **发布评审与多环境晋升** | 部分 | 用户 Agent 已有 revision 与发布快照；工作流无评审与多环境晋升。参照 n8n Reviews + Promotions | 08/FR-V2-1 | v3.2 |
| A8 | **Agent 台账与执行成本归因** | 部分 | 有审计与运行配额，无"谁拥有、花多少、表现如何"的 Agent 级台账，无按任务结果归因成本。参照 LangSmith Fleet、Manus 三指标 | 08/FR-V2-2 | v3.2 |

排期依据：A2 / A3 是纯协议层对齐，不依赖其他模块，越早做越能避免服务端升级后失效，故紧跟 v2.9.2 进 v2.9.3。A4~A8 都建立在持久化运行记录之上（审批要可恢复、台账要有可信记录、评测要可回放），依赖 v3.0 的工作流生产化，故并入 v3.2。

### 5.2 不做（明确排除，防止反复）

| 能力 | 谁在做 | 不做的理由 |
| :--- | :--- | :--- |
| 可视化 Agent 画布作为卖点 | （已退场）OpenAI Agent Builder、扣子、元器 | 总纲 §1.1 明确不做；OpenAI 2026-11-30 关停、国内集体退场，外部证据充分。画布保留为确定性编排的编辑界面 |
| 个人通用 Agent 入口（写作/出图/剪片/建站一站式） | Manus Studio、ChatGPT Work、WorkBuddy | 总纲 §1.1 明确不做；该赛道由掌握流量入口的大厂通吃 |
| 个人云电脑 / 通用 Computer Runtime | Manus Cloud Computer、Manus Cue、QClaw（已停运） | 总纲 §1.2 明确不做；成本结构不成立，QClaw 上线 9 个月即停运是直接反例 |
| "自主改进 Agent"做成产品功能 | LangSmith Agent Improvement Engine（官方仅列为产品矩阵一项，具体机制本次未核实） | 不做的依据是千智自身原则，而非竞品做法：RSI 候选进入生产必须经人工采纳（模块 16 FR-13/14 已确立，禁止自动覆盖生产配置）。无论竞品是否含人工闸门，这一原则不放松 |
| 自研跨厂商 Agent 互联协议 | A2A / AG-UI | 协议已由基金会中立托管并被各大运行时适配，自研是重复投入；需要时做兼容端点即可 |
| MCP 已弃用特性（Roots / Sampling / Logging） | 规范已弃用 | 千智客户端未实现这三项，没有历史包袱；对齐新版时不要补 |
| 独立售卖的评测平台 | （已关停）OpenAI Evals | OpenAI 让位 Promptfoo 说明通用评测平台单独收费难以成立；评测应长在资源与运行时上（见 A5） |
| MCP Apps（MCP 服务端交付内嵌 UI） | MCP ext-apps | 需要前端渲染第三方 UI 的宿主与安全模型，投入大；当前无明确客户需求，列入观察 |
| 跨会话记忆库 | 百炼 Memory Store、ADP 记忆库、n8n 情景记忆 | 国内已成标配，但千智尚无明确场景验证其价值，且与数据边界（教育场景的未成年人数据）耦合深。**列入观察而非永久排除**：它是模块 16 期三"经验记忆层"的前置依赖（见模块 16 §8 期三），待教育线出现真实需求或期三启动评估时再立项，现在不预先建设 |
| Agent 支付、Agent 身份的新协议 | AP2、x402、CIMD | 窗口内协议层无明显进展（AP2 自 2026-04 零提交）；与千智当前客户场景无关 |

### 5.3 需要拍板的一项

**A1 可迁移应用包落在哪个模块**，两种处理方式：

- **方案甲**：新立模块（下一个空号），定义包格式、版本、依赖解析与导入重建。这是模块级需求新增，需求版本再升一位（v2.6 → v2.7）。
- **方案乙**：作为模块 09（Agent 高码与工具链）的增补节，不新增模块。

倾向方案甲：包是跨 Agent / Workflow / Skill / Knowledge 的独立交付单元，有自己的生命周期与验收标准，塞进任何一个现有模块都会让该模块职责变模糊。但新立模块是需求版本升级，按 §5 同步义务要改三处，需要你确认。**定稿前 A1 不占需求版本、不进任何窗口**；其余七项已登记，不受此项影响。

## 6. 横向观察

1. **Agent 取代工作流成为平台一级资源**（n8n、Dify、LangChain、OpenAI 一致），且清单趋同：版本—发布—审计—台账。千智的资源模型正在这条主线上。
2. **画布作为核心卖点被证伪**，但 Dify / n8n 证明画布可作为辅助能力与 Agent 化共存。
3. **工具调用从"能力问题"变成"权限与审计问题"**（LangSmith Tool Gateway、Claude Code 权限分层、MCP 企业授权、n8n 凭据治理）——这是千智"可信执行"的竞争壁垒所在。
4. **审批被产品化为跨渠道基础设施**，不再是聊天内的按钮。
5. **评测的分化**：长在资源与运行时上的活下来，独立售卖的关停。
6. **可观测性收敛到 OpenTelemetry + GenAI 语义约定**，自建观测面板已无必要。
7. **执行经济学被摆上台面**：Manus 三指标、LangSmith 按结果追踪支出。成本效率可以从内部指标升级为对外卖点。
8. **异步与事件触发成为默认形态**，定时 + 事件 + 断点续跑应视为执行底座的必备能力（千智模块 17 已在 v2.8 排期）。

## 7. 方法与局限

- 来源以官方博客、changelog、GitHub releases、规范原文为主；第三方媒体仅作线索。MCP 规范、OpenAI 弃用页、教育部行动计划三处关键事实由本人二次抓取原文核对。
- 本次环境的网络策略屏蔽了部分域名直连，少数条目（OpenAI DevDay 2026 细节、SAP 政策条款、部分 Microsoft Ignite 分项）只有搜索摘要，已标"中"或"低"。
- 以下条目**未找到官方来源**，仅作线索不作依据：Manus"国内版"；Grok Bot / Genspark 国内版；Kimi 会员套餐改版；华为 FusionStage；n8n 国内企业采用数据；Salesforce AgentScript。
- 竞品自报的性能数据（Manus 的成本降幅、华为的服务企业数等）未经第三方验证，引用时须注明"自报"。
- 本文是决策输入。采纳项进入产品文档后以 PRD 为准，本文不再重复需求定义。

## 8. 修订记录

| 版本 | 日期 | 内容 |
| :--- | :--- | :--- |
| 1.0 | 2026-11-27 | 首版：海外 9 家 + 开放协议 4 项 + 国内格局与政策；采纳 8 项、不做 12 项、待拍板 1 项 |
