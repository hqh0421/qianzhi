# 千智 Agent Engine / SDK 开源与企业化路线（v0.1 规划）

> 按需核对（2026-12-25）：保留需求编号、版本登记、历史依据和候选验收；不进入默认上下文，已发布版本/旧排期不是当前 V3 完成度。当前原则与现行入口见 [V3 白名单](../ACTIVE_DOCUMENTS.md)。


> 2026-12-22 产品决策。目标：将现有千智 v3 沉淀为生态内可复用的通用 Agent 工程运行引擎，垂域产品通过 SDK 快速开发。先内部可用，经过实测再向外发布。日期是目标窗口，不代表已完成、商用 SLA 或承诺一线水平。
>
> **2026-12-25 架构收口决策**：移除原 `sdk/`（远端平台 HTTP 客户端 `qianzhi-sdk` / `@qianzhi/sdk`），避免与进程内开发 SDK 产生歧义。外部对千智平台的远程调用统一走 **CLI / MCP**；千智系所有产品（含智御 ZhiYu 及后续垂域应用）的 Agent Harness 与快速开发底座统一使用独立开源仓库 **`qianzhi-harness`**（[GitHub](https://github.com/hqh0421/qianzhi-harness) / [Gitee](https://gitee.com/xiaohuanghexiaofu/qianzhi-harness)，Apache-2.0）。

## 1. 定位与边界

千智 = Agent Engine（执行内核和服务）+ SDK（开发者入口）+ 千智 Web/移动客户端（首个参考应用）。只保留一个执行语义和状态来源，支持企业内网服务、单机 Docker sidecar；不让每个 SDK 自己复制运行循环。待公共内核解耦后再评估进程内嵌入式运行（Python），不是第一期必须项。各垂域产品负责业务对象、数据授权、确定性计算/规则、确认和持久业务回执，千智负责意图理解、上下文、任务计划、工具与子 Agent 编排、审批挂起/恢复、成本与事件；智枢负责身份/资产/权限与算力账本，知序负责事实证据，明鉴负责评测和发布准入。

商业化差异化不能只宣称多 Agent：主打模型可更换、私有化、从自然语言到可核对业务结果的可信工作交付，跨产品权限、证据、预算、审批、重放与回执串成闭环。内部真实业务先证明减少接入和长期维护成本。

## 2. 2026-12-22 基线与一线对标（文档核查，未完成横向实测）

| 参照 | 官方材料支持的重点 | 千智应对 |
|---|---|---|
| OpenAI Agents SDK | Python/TS 都能开发 Agent，工具、handoff、审批和 tracing [官方 SDK](https://developers.openai.com/api/docs/guides/agents/sdk) | 双语言极简 SDK、类型化工具和事件、同样轻量的首次接入 |
| Anthropic Claude Agent SDK | 复用 Claude Code 的工具循环，具备会话、hooks、子 Agent、权限、技能与 MCP [官方文档](https://code.claude.com/docs/en/agent-sdk/overview) | 上下文/工具动态加载、隔离子 Agent、可插拔 hooks；按官方许可边界使用，不能把包装 SDK 的许可等同于运行程序许可 |
| LangGraph / Deep Agents | 长任务持久化、检查点、人工介入、可观测；高层 Agent Harness 与运行时区分 [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview) [LangChain OSS](https://www.langchain.com/oss-overview) | 把重启、跨请求审批与并行失败恢复当硬门槛；沿用现有独立上游差分环境 |
| Google ADK / Agent Runtime | 多 Agent、部署、会话和评测 [ADK](https://developers.googleblog.com/en/agent-development-kit-easy-to-build-multi-agent-applications/) [部署](https://docs.cloud.google.com/gemini/platform/build/runtime/quickstart-adk) | 本地和服务端同契约；A2A 与跨 Agent 互操作 |
| Microsoft Agent Framework | agent/harness/workflow 分层、状态、显式工作流与人机协作 [官方概览](https://learn.microsoft.com/en-us/agent-framework/user-guide/overview) | 既支持开放式自主执行，也支持受控业务流程；不强迫所有任务走 DAG |
| 阿里 AgentScope | Python SDK、模型和工具、上下文、权限与应用服务；Java 分布式形态 [官方项目](https://github.com/agentscope-ai/agentscope) [Java](https://github.com/agentscope-ai/agentscope-java) | 多模型/国内环境兼容，便捷注册 Tool/Skill/MCP，后续 Java 客户端非重复引擎 |

本地核查基于千智 v3 检出 a1d7834b：生产目录已有 agent/engine/loop.py、checkpoint.py、hooks.py、model.py、streaming.py、suspend.py；framework 包含 deferred_tools、native_subagents、required_plan、host_tools、model_adapter；API 已有 runtime run/resume、chat/stream、events、registry workspace-agent run/trial-run、Skill/MCP 注册。内核已有自有模型协议和快照/审批边界；代码存在不等于可靠性验收通过。当前未发现独立对外可安装 SDK 包目录，且根目录未见全仓开源许可证。现有长任务 mock 仅实测持续执行通过，真正并行与进程重启恢复仍需验证。既有内核稳定路线及旧差分报告要以当前提交重验为准。没有任何对标项目已实际被测试或证实整体追平。

## 3. 自研还是复用：明确停止线

现有千智 native kernel 保持默认，不新造第二套。自有且稳定的内容是 (a) 公共任务/事件/审批/回执契约，(b) 企业策略授权、租户/身份与业务写入接口，(c) checkpoint/幂等的可观察语义与回归 gates，(d) 内部产品上的工作交付闭环。自有不代表每个实现都必须自写。抽出 EngineBackend 接口，只有实际需要才加替换后端；候选实现未被接受前不承诺对外接口。

- P0 同一合成任务集比较现有 native、固定版本 LangGraph、AgentScope；OpenAI Agents SDK、Google ADK 先做 API 易用性与关键能力参照，适用时追加可复现对照。官方文档不能代替实测。遵循现有 upstream_alignment 的固定依赖隔离，不引回生产依赖。

- 决策表：正确且安全的任务完成率、重启/断连恢复、审批/撤权和幂等、并发/队列、资源成本、SDK 兼容和迁移工作量、许可证及维护安全。必须同时满足硬性安全门槛。若候选能以更低维护成本满足同一契约且性能/可靠性有明确收益，则采用；若只是 Star 多、缺关键业务语义或引入高迁移/许可风险，则只复用成熟做法或组件。

- 现有成熟工具优先使用：OpenAPI schema/codegen、JSON Schema、HTTP/SSE、OTel、PostgreSQL、成熟 sandbox、故障注入/压测工具。MCP 用作工具协议 [MCP 规范](https://modelcontextprotocol.io/specification/2026-07-28)；A2A 用作服务间 Agent 交互的可选兼容层 [A2A](https://a2a-protocol.org/latest/specification/)。先确定版本并通过合同测试，不能把协议存在宣传为已兼容。

- 不为抽象美观一次性重写现有 backend；不要为每个语言单独实现执行引擎；不复制别人代码而不做权利与依赖审查。引擎替换需要差分回归、迁移/回滚证明，仅在验收后合入主线。

## 4. SDK 产品契约（拟定，不是当前接口）

| 层 | 候选包/接口 | 职责 |
|---|---|---|
| 协议 | OpenAPI + JSON Schema，版本化 run/event/tool/approval/artifact/usage | 一套协议源生成类型、兼容性 diff 和契约测试 |
| Python Harness SDK | 独立仓 `qianzhi-harness`（v0.2.0 · Apache-2.0：[GitHub](https://github.com/hqh0421/qianzhi-harness) / [Gitee](https://gitee.com/xiaohuanghexiaofu/qianzhi-harness)） | 进程内嵌入式 Agent Runtime & Harness（对标 AgentScope），统一服务千智系全部垂域产品；内置 `AgentLoop`、`SqliteAgentStore`、五层 Harness、三档模型适配与四大循环范式 |
| 远端调用入口 | CLI / MCP（替代已移除的 `sdk/` HTTP 客户端） | 外部系统或 IDE 对千智平台的远程调用统一通过 CLI 与标准 MCP 协议接入，不再维护独立的 `qianzhi-sdk` / `@qianzhi/sdk` 瘦客户端 |
| Engine Service | 现有 v3 API 兼容层 | 持久任务、事件、权限、模型/工具编排、业务回执、恢复 |
| CLI & samples | qianzhi CLI（候选） | 本地起服务、初始化示例、mock/no-network 测试、诊断；不上传私密材料 |
| 后续 | Java/Go client 可先通过 OpenAPI 生成 | 等两个语言内部落地后，再按客户需求深化；不做多语言运行时 |

用户接入示意（概念伪代码）：注册带类型/授权的行业工具 → 创建 Agent（目标、模型、工具、规则版本）→ start(input, context, idempotency_key) → stream(cursor) → 等待审批或结果 → 读取可追溯回执。不能依赖提示词作为授权。业务写入应有审批绑定（对象+操作+参数摘要+权限+版本）、幂等键及独立业务回执；超时未知状态先查回执、不能盲目重试。

运行合同必须覆盖 queued/running/waiting_input/waiting_approval/paused/succeeded/failed/cancelled/unknown_reconcile；标识 tenant/workspace、agent/version、run/session、step/attempt/call_id、单调事件序号/游标、parent_run、trace_id 和关联业务回执。断线可重订阅、重放去重不重执行业务动作；重新授权仅恢复允许范围。工具输入输出最小化、按权限发送；不要求输出隐藏思维链。已存在的千智 API 保持兼容，公共 API 不直接暴露数据库模型或内部 FastAPI handler。

## 5. 开源与企业商业化（拟议边界）

- Community/Core：可安装 SDK、协议、核心运行与单节点自部署、基础身份/授权、审批、事件、故障恢复、模型/工具适配及合成回归套件、真实可运行示例。**安全基本能力不作为付费才有的缺陷修补。** 推荐公用自有包 Apache-2.0（最终须权属、贡献者、第三方素材/依赖与法律审查；目前不要给整个私有仓仓促改许可证或公开）。中英文文档、README、贡献指南、行为准则、安全报告渠道、CHANGELOG、兼容矩阵、SBOM、可重复构建、签名发布、CVE 处置及明确支持版本。

- Enterprise：智枢企业策略、组织与 SSO/审计管理、跨实例高可用、受控发布、集中策略与明鉴报告、多租户运营、离线镜像、备份/恢复、升级和商业支持。内部核心与外部企业扩展通过稳定接口隔离，私有业务插件不默认开源。

- Cloud：托管执行容量/并发/存储、算力包和模型/工具实际消耗、组织治理与 SLA；不以“卖 token”作为唯一收入。先计量、预算预占、对账再收费。建议按工作空间+执行容量/企业部署规模+实际算力组合报价；价格等真实运营成本后定。社区允许自托管、数据可导出，避免人为绑架客户。

- 公开发布前另行审批：经过许可证/知识产权、依赖、秘密/客户数据扫描，不公开现有私有业务源码、认证配置或客户素材。包名、公开仓位置和版本策略由产品确认；不要直接将现有私有仓切换可见性。

## 6. 排期（小团队 + AI，前置通过再进入下一阶段）

| 窗口 | 交付 | 验收门槛 |
|---|---|---|
| W1–2（12/23–1/5） | P0 公共合同、现有 API 差异/能力清单，意图理解否定/指代缺口，mock 差分平台搭起 | 30+ 合成/固定用例；对 native、LangGraph、AgentScope 至少三者输出可对照报告；真实外部模型费用未批准则只跑 mock，不能声称语义质量持平 |
| W3–4（1/6–1/19） | 私有 0.1 alpha Python/TS SDK、SSE 游标、start/get/cancel/approval 入口；千智云+知序贯穿千智执行 | 两语言同契约；安装和 demo 在干净环境自测；两个垂域业务接口替换掉各自重复编排，不改业务数据权属 |
| W5–6（1/20–2/2） | 长任务、并行子 Agent、权限撤回、write idempotency、快照升级；明鉴接收真实结构化合成证据 | 真实 PG/Docker 故障与并发试验；进程重启不丢任务，审批恢复不重复写，跨租户/超预算零误放；24h mock soak 及可复验报告 |
| W7–8（2/3–2/16） | 0.2 开源预览候选：可安装包、示例、文档、版本兼容、CI 和安全合规；智算/价格之外至少一条只读或草稿迁移 | 盲测新开发者首次接入目标 15 分钟；对照原实现工程时间/代码复杂度；公开前权利和秘密扫描过关，人工确认发布 |
| W9–12（2/17–3/16） | 企业私有化 beta 候选，接通智枢预算与模型/资产治理、明鉴门禁和部署运营；商业试点 | 跨产品闭环、两租户、授权撤回、灾恢复/升级/回滚，成本对账；真实业务负责人签字及生产授权。未过门槛则延期，不宣布 GA |

这些是连续研发窗口估算，不与既有千智 v3.1/v3.2 业务排期争抢：优先复用在销售方案、任务持久化的原有交付里，避免另走独立重构大项目。后续移动端与 Web 使用同一 SDK/服务任务状态与权限回执。实际排期以 W1 差分结果和人力确认滚动更新。

## 7. 对标验收口径：以可复现结果取代“功能列表追平”

- 最少 30 个合成合同场景（意图、工具、审批、失败/重试、并行、证据/产物、撤权/跨租户；覆盖否定约束）；模型语义集另用冻结的至少 50 条留出任务、同模型/版本、同预算、同工具、同环境，至少三次重复，并公布失败类型和置信区间。不同模型或工具不能直接比较胜率。

- mock 阶段不调用真实模型；真实质量评测必须有独立费用上限，经批准才运行。用明鉴评分、人工仲裁与安全硬规则。指标包括业务完成率、无依据结果、误路由/不必要澄清、误放行/误拦截、平均调用次数和成本、P50/P95 延迟、恢复率、事件重复和丢失率、资源占用；模型时间单独列出。

- 目标（非现有成绩）：危险动作/跨租户/审批绕过 0 例；重复提交不重复产生业务效果；持久任务状态可核验；两 SDK 同一 contract 全绿；规定测试环境中的延迟、内存及并发吞吐与参照比较后再定具体预算。24h soak 内无失控任务或账本不一致。未达到则门禁失败，不能因平均评分高而豁免。

- 每个增量独立分支开发→合成样本/离线 mock 验收→必要时真实 PG/浏览器/移动端验收→合入 v3→校验远端→删除已合并开发分支；生产及公开发布另行授权。

关联现有：[Agent 内核稳定性](../tech/agent/AGENT_KERNEL_STABILITY_ROADMAP.md)、[Harness 装配](../tech/agent/HARNESS_STACK.md)、[产品路线图](roadmap.md)。

## 8. P0 意图理解模块迭代（新增明确需求）

- P0-I1：保守 fast path。否定、限制、解释性问法，以及显式不使用联网/工具等意图，不得仅凭词命中直达专业 Agent；修复已复现「不要联网，解释网页与网站的区别」误路由 research。仅修路由不等于禁止实际联网，需后续运行时授权验收。

- P0-I2：定义可复用 IntentDecision（目标、领域、实体、上下文、限制、允许/禁止动作、缺口、需澄清、风险及路由依据），固定置信度不得宣称为模型概率，规则仅用于无歧义高精度快路由。大模型复用主 Agent 本轮理解，不强制新增分类调用。

- P0-I3：Harness 执行前将显式用户限制与系统/业务权限交叉验证，不因模型或路由输出而扩权；验证实际网络、工具调用和业务动作，不只检查分类标签；失败时返回安全澄清。

- P0-I4：用明鉴建设合成/留出意图集：否定、双重否定、引用/注入、多轮指代、附件、多领域任务、模糊对象、越权、普通问答。对照误路由率、工具不必要调用率、澄清率、实际违规率，规则和语义质量分别验收。

- P1：千智云/价格之外通过同一决策协议和领域插件复用，不急于删除已有确定性业务规则或证券实体解析。先做双轨同样本比对，再有界切换。

## 9. 明鉴 P0 产品意图测评（2026-12-22 核查新增）

当前明鉴 v1 本地提交 ad6ca7785：已有结果、工具正确性、轨迹评分、观察工具名规则，但未发现独立意图评分器；千智 adapter 的 NormalizedAgentResult 未保存结构化 routeDecision。12/23–1/5 与千智 P0 同期：先定义共享 IntentDecision 及预期样本 schema，再由 adapter 保全路由和后续执行观察；分别计算意图/实体准确率、约束遵守、澄清质量、多轮/复合任务命中和非必要工具调用；缺证据为待审而不是零或通过。越权或实际违反否定指令是硬失败，不得被答案高分抵消。UI 增加意图维度、数据集字段映射、证据路径与人工复核，测试集由人工标注并保留独立留出。使用合成数据、mock 模型，真实模型费用另行获准。

## 2026-12-22 开发增量

千智 v3 已合入 b8911ccc（离线引擎差分诊断，非正式 parity 门禁）、aa38c95b（幂等缓存 fail-closed）、5e80832f（意图快路由与可观察证据、实际禁止动作门禁待补）；以实际回归结果和后续发布记录为准。SDK 初版仅接入现有 API、私有预览，不宣称稳定商用、完整长任务恢复或服务端授权保证。
