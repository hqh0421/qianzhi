# V2 Agent Harness 自我改进（递归 Harness 优化）

> 文档版本 v2.0｜适用版本：V2｜状态：期一实施中（2026-11-10 起）：任务集 v0 已交付；冻结边界、候选绑定、提案器（FR-1~4、FR-20）、实验执行隔离（FR-5~7、FR-11）、明鉴对接层（FR-8）、成对盲评与回归门禁（FR-9~10）、优化对比报告（FR-12）、人工采纳与回滚（FR-13~14）、全动作审计（FR-21）已落地，244 项 RSI 测试 + 真实 PostgreSQL 迁移/实验生命周期冒烟通过；**FR-18 真实模型一键优化端到端已于 2026-11-12 本地灰度闭环**（小米 mimo 真模型：发起→Celery 编排→基线深研→观察归约→健康门→no_change 结论，灰度实测五处缺陷已修，见映射表 2026-11-12 条目），FR-19 跳转入口已留但明鉴栈未部署、跳转目标未实测；候选实验/盲评阶段（③④）的真实模型路径待「基线出现真实失败样本」后补跑，明鉴真实 HTTP 联调仍欠，不宣称 FR-19 已验收｜更新时间：2026-11-12｜上级入口：[V2 产品规划](README.md)

> 文档职责：定义"Agent Harness 自我改进"能力的需求来源、用户范围、产品边界、分期与验收。执行契约、数据模型、明鉴集成细节由[提示词工程架构](../../tech/agent/SYSTEM_PROMPT_ENGINEERING_ARCHITECTURE.md)（含第 14 节明鉴集成）、[Agent Harness 架构](../../tech/agent/AGENT_HARNESS_ARCHITECTURE.md)负责；本文不构成第二套架构，技术段落仅作落地评估。

## 1. 结论

立项合理。借鉴 Google Harness²（arXiv 2610.14224，2026-10 开源）的思路，在千智上建设"模型权重冻结、递归优化 Agent Harness（提示词、工具、执行参数、编排、经验）"的半自动能力：平台自动生成候选变体并在任务集上做对比实验，明鉴（MingJian）承接评测闭环给出质量结论，达到验收线的候选由人工一键采纳为新发布版本，退化随时可回滚。

四项核心边界（已确认）：

1. 优化范围：Agent 配置全量（`draft_spec`）+ 后期扩展到超级智能体编排/委派层 + 经验记忆层；模型选择与知识库绑定属 workspace 级配置，暂不进入自动优化范围。
2. 验证信号：由明鉴承接评测闭环（离线 Dataset/Experiment + LLM-as-a-Judge 对比评审），场景评测集作回归兜底；在线 Trace 监控在期二接入。
3. 采纳方式：半自动——自动实验、人工采纳；禁止任何自动覆盖生产 Prompt / 生产配置。
4. 适用对象：内置子代理先行（期一），用户自建 Agent 后开放（期二）。

该能力为纯增量：不改变统一 Core、权限、审批、状态、Trace 的既有语义；主链聊天与执行不依赖优化器可用性。

## 2. 背景与立项来源

### 2.1 Harness² 调研摘要

Google Cloud AI Research 与西北大学合作，2026 年 10 月发布并开源 Harness²：Recursive Agent Harnessing for an Open World（arXiv 2610.14224）。核心内容：

- 定位：不改模型权重，递归改进模型外围的"Harness"（提示词、工具、记忆、技能、编排），作为微调之外的改进路线。
- 两层递归：
  - 任务级：contrastive Propose-Probe-Compose——提出 harness 改动 → 在同一任务上执行候选与基线 → 对比执行轨迹、择优合成新 harness；支持并行/串行递归扩展预算。
  - harnessing 级：从历次改动中提取经验，更新"持续改进 harness"本身，让系统对未见任务的自适应能力持续变强。
- 关键特性：不依赖真值验证器（open world 无 ground-truth），靠对比轨迹引导编辑方向。
- 效果：WorkBuddy-Bench 最高 +11.5 分、JobBench +4.5 分、LAB +11.8 个百分点；在 GLM-5 与 Gemini 3.5 Flash 上验证；收益随递归预算增长。
- 相关前作：RRSI（Regularized Recursive Self-Improvement of Agent Harnesses，2026-09），以正则化防止递归优化导致的能力退化。

### 2.2 与千智的契合判断

千智是高适配宿主：Agent 配置即结构化 JSONB 且有不可变发布快照（可实验、可回滚），执行轨迹三层落库且可 replay，验收门禁与 LLM-as-judge 已在主链运行，`agent-scenarios/` 是现成任务集载体，且已有"AI 生成草稿 + 按补充要求迭代"的产品先例。主要缺口是任务级评测闭环与优化器，两者恰好由明鉴（Opik 2.2.42 全栈：Dataset、Experiment、Trace/Span、自定义指标、LLM-as-a-Judge、在线评估、Prompt Optimizer）补齐。

## 3. 产品目标

1. 让平台内置子代理的 Harness 质量可以随任务集迭代提升，且每次提升可解释（指标 + 评审结论 + diff）、可回滚。
2. 把"优化 Agent"从一次性 AI 生成升级为"实验驱动的持续改进闭环"。
3. 评测能力沉淀在明鉴，形成千智侧可复用的任务数据集与实验资产，不另造第二套评测系统。
4. 为用户自建 Agent 提供"优化我的 Agent"自助能力（期二），成本计入用户配额。

非目标：不做模型权重/微调类优化；不做无人值守全自动采纳（期三仅评估白名单内的有限自动）；不做跨租户经验共享。

## 4. 目标用户

| 用户 | 场景 | 期次 |
| :--- | :--- | :--- |
| 平台运营/Agent 研发 | 持续改进内置 7 个子代理（research/knowledge/rpa/file/data/skill/workflow）与超级智能体编排质量 | 期一 |
| 工作区管理员/Agent 创建者 | 在自己的 workspace 内对自建 Agent 发起优化实验、查看对比报告、采纳或回滚 | 期二 |
| 租户普通用户 | 无感受益：绑入超级智能体的 Agent 更强；可在会话中感知 Agent 行为改进 | 被动 |

## 5. 概念模型与术语映射

| Harness² 术语 | 千智对应物 |
| :--- | :--- |
| Harness（模型外围配置） | Agent `draft_spec`：instructions / toolNames / workflowRefs / maxSteps / executionStrategy；期二扩展到委派与路由提示词的获准 PromptBlock |
| 候选变体（candidate harness） | draft_spec 候选版本（含变更理由与针对的任务范围） |
| 任务集 | `agent-scenarios/`（agent.yaml + prompts/system.md + evals/*.yaml）固化为明鉴 Dataset |
| Propose（提案） | 变体提案器：基于基线轨迹的问题归因，生成候选 spec / 获准 block 的改动 |
| Probe（探测） | 实验 Runner：候选与基线在同一 Dataset 上批量执行千智 Agent（走统一 chat 入口） |
| Compose（合成） | 指标对比 + LLM-as-a-Judge 盲评对比 + 提案器合成下一轮候选 |
| 正则化防退化 | 场景集回归兜底 + holdout 分离；任一回归场景显著退化即判不合格 |
| harnessing 级改进 | 经验记忆层：改进经验的结构化沉淀与复用（期三，依赖长期记忆存储落地） |

## 6. 功能需求

### 6.1 变体提案（Propose）

- FR-1 运营/用户可对目标 Agent 发起"优化实验"，输入为：目标 Agent、任务集（默认该 Agent 关联场景集）、优化关注点（可选自然语言）、递归预算（轮数与每轮并行候选数上限）。
- FR-2 提案器输入包括：当前 spec（或获准 PromptBlock）、基线执行轨迹摘要、历史实验结论、本轮关注点；输出为结构化候选变体，每个候选必须附变更理由与预期影响面。
- FR-3 候选只允许引用目标 workspace 已配置且已授权的工具、技能与工作流；不得新增连接器、不得请求越权工具。
- FR-4 触碰[冻结边界](#7-冻结边界)的提案直接拒绝并说明原因。

### 6.2 实验执行（Probe）

- FR-5 候选与基线在同一任务集上按相同模型角色策略执行；执行走统一 Agent 入口，事件、Trace、配额语义与正常会话一致。
- FR-6 实验任务为异步后台执行（Celery 任务 + 进度可查询），支持取消；实验负载计入发起方配额，并有单实验成本上限。
- FR-7 实验期间不产生用户可见会话；实验产物（轨迹、评分、报告）与生产会话数据隔离存储。

### 6.3 质量验证（明鉴评测闭环）

- FR-8 评测由明鉴承接：任务集固化为明鉴 Dataset；每轮实验在明鉴生成 Experiment，输出指标对比。
- FR-9 除指标外，对候选与基线的执行轨迹做 LLM-as-a-Judge 对比盲评（复用明鉴 Judge 与千智 `acceptance.py` 验收原语），输出结论（更优/持平/更劣）与证据引用。
- FR-10 场景评测集（`evals/*.yaml` 扩展为 rubric 化）作为回归兜底：候选必须整体不劣于基线，且关键场景无显著退化，方可进入待采纳状态。
- FR-11 holdout 场景与训练场景分离，防止对公开样本过拟合（对齐提示词工程架构 §13）。

### 6.4 半自动采纳与回滚

- FR-12 实验结束产出"优化对比报告"：指标对照表、judge 结论、逐项 diff、成本清单、回归结果、明确建议（建议采纳/不建议/证据不足）。
- FR-13 采纳动作 = 人工确认后按既有发布流程生成新 revision 并发布；老 revision 永远可一键回滚。报告与采纳记录入审计。
- FR-14 任何情况下不允许自动覆盖生产 Prompt 或生产配置；明鉴 Prompt Optimizer 仅在获准 block 范围内提案（对齐提示词工程架构 §14）。
- FR-15 期二起，发布后的 Agent 由明鉴在线链路持续监控；监控发现显著退化时告警并支持快速回滚（人工确认）。

### 6.5 经验记忆层（期三，评估中）

- FR-16 每次实验与采纳的结论沉淀为结构化"改进经验"（问题归因 → 有效改动 → 适用范围），供后续提案参考，形成 harnessing 级持续改进。
- FR-17 依赖跨会话长期记忆存储落地后实施；落地前以明鉴 Experiment 元数据 + 千智实验报告作为过渡载体。

### 6.6 界面

- FR-18 优化面板（期一挂在内置子代理管理侧，期二出现在用户 Agent 详情页）：**客户只做「一键发起」与「采纳 / 回滚」两个决定**。任务集装载、基线执行、候选提案、对比实验、成对盲评、报告生成全部由后端编排；客户可见的只有阶段进度、结论、可采纳候选与历史优化记录。（2026-11-11 用户决策：客户尽量少感知，把引擎做强；口径修订见 §9.2.2）
- FR-19 明鉴侧保留评测详情入口（Experiment/Dashboard 跳转），千智侧不重复建设指标明细页；面板在配置 `NEXT_PUBLIC_MINGJIAN_BASE_URL` 时显示 `/datasets` 跳转，未配置则隐藏。

### 6.7 权限与审计

- FR-20 期一仅平台运营角色可用；期二工作区内按 Agent 编辑权限控制发起与采纳。
- FR-21 全部动作（发起、取消、采纳、回滚）写审计事件；实验报告与采纳依据长期保留。

## 7. 冻结边界

以下内容不进入优化范围，提案器与明鉴 Prompt Optimizer 均不得触碰：

1. 权限、审批、信任边界类 PromptBlock 与运行时硬门禁（删除/外发审批、注入防护、schema 校验）。
2. executionReport 信封与子代理结果验收契约（`acceptance.py` 硬门禁部分）。
3. 领域事实与角色契约的平台不可变层。
4. 工具与连接器的增删：候选只能在已配置、已授权的目录内选择。
5. workspace 级模型配置与知识库绑定（进入自动优化范围需另行立项）。
6. 生产发布动作本身：永远人工触发。

## 8. V2 分期

### 期一：内置子代理闭环（MVP）

- 对象：内置 7 个子代理之一（建议 research 先行，任务集最成熟）。
- 范围：draft_spec 全量优化（instructions、toolNames、maxSteps、executionStrategy）；明鉴离线链路（Dataset → Runner → 千智执行 → Metrics → Experiment）+ Judge 对比评审；半自动采纳。
- 前置条件：明鉴部署基线与 SDK 版本记录（当前本地无可解析 Git HEAD，需记录镜像与 SDK 版本）；`agent-scenarios` 固化为明鉴 Dataset。
- 完成标准：一条从"发起 → 候选实验 → 对比报告 → 人工采纳 → 新 revision → 可回滚"的完整闭环跑通，且回归兜底判定有效（构造一个故意劣化的候选，验证被判不合格）。

### 期二：用户 Agent 开放 + 在线监控 + 编排层

- 对象：扩展到用户自建 Agent（workspace 内自助）与超级智能体委派/路由提示词的获准 block。
- 新增：在线 Trace 接入明鉴（AgentTraceExporter：默认关闭、异步、有界队列、熔断、fail-open、脱敏）；发布后监控告警与回滚联动；实验成本计入用户配额并展示。
- 完成标准：用户在自己的 workspace 内完成一次自助优化闭环；Exporter 开启后明鉴可观测真实会话轨迹且脱敏生效。

### 8.1 主链接入分两批（2026-11-10 决策）

- **批一**（期一交付范围内）：只做离线实验链路——任务集跑批、候选执行、Judge、报告、人工采纳与回滚。主链不读 RSI 任何数据，对线上对话零影响。
- **批二**（期一验收通过后）：候选会话绑定查表（`conversationId` → 候选 revision）。查询 **fail-open**：查不到、超时、表未建就回落基线配置，不阻断对话；不得在主链组装路径上做重试或串行等待。合入前必须在真实 PostgreSQL 上验证迁移与并发读，未验证不合并。

拆批原因：期一的价值在"能测出好坏"，不在"立刻改线上"。把绑定查表塞进期一会让一个可离线完成的闭环变成主链改造，风险与工期都不划算。

### 期三：经验记忆层（评估中）

- 前置：跨会话长期记忆存储落地。
- 内容：改进经验沉淀与复用（FR-16/17）；递归预算自动调度；白名单内有限自动采纳的评估。
- 本期不承诺上线时间，仅作为演进方向记录。

## 9. 技术架构评估（不构成实现契约）

### 9.1 复用清单

| 能力 | 现状 | 位置 |
| :--- | :--- | :--- |
| 可版本化 Agent 配置 | draft_spec JSONB + 不可变 revision 快照，天然支持实验与回滚 | `backend/app/models/workspace_agent.py` |
| 执行轨迹 | agent_run_events + 会话消息 + LangGraph checkpoint，支持 replay | `backend/app/models/agent_run_event.py` 等 |
| 验收原语 | 硬门禁 + LLM-as-judge（passed/rejected/needs_information + confidence） | `backend/app/core/agent/acceptance.py` |
| 场景评测 | 场景包 `evals/*.yaml` 的 run_eval；`backend/evals/` 指标脚本 | `backend/app/core/agent/harness/scenarios/runner.py` |
| AI 迭代配置先例 | 草稿生成器 currentDraft + requirementHistory 迭代模式 | `workspace_agent_catalog_service.py` |
| 异步承载 | Celery + lifespan 调度循环 | `backend/app/tasks/` |
| 任务集载体 | agent-scenarios（legal-research 等） | `agent-scenarios/` |
| 评测平台 | 明鉴：Dataset/Experiment/Trace/Judge/在线评估/Prompt Optimizer | `D:/AI/MingJian`（Opik 2.2.42 全栈） |

### 9.2 新建清单

1. 变体提案器服务（复用草稿生成器的迭代模式，升级为带评分反馈的迭代）。
2. 实验编排任务（Celery）：候选批量执行、状态机、取消、成本记账。
3. 千智 ↔ 明鉴集成：Dataset 固化契约 + Experiment 上报 +（期二）AgentTraceExporter。
4. 优化面板前端（Agent 详情页新分区）。
5. 采纳工作流（报告 → 人工确认 → 发布 revision → 审计）。
6. （期三）经验库存储。

#### 9.2.1 提案器的实现取舍（2026-11-11 定）

提案器（FR-2）不把"是否合规"交给模型自述，而是**模型提想法、代码做判定**：

| 环节 | 由谁判定 | 规则 |
| :--- | :--- | :--- |
| 可改字段、类型、范围、工具授权、执行策略 | 代码（复用冻结边界校验器） | 任一违规整体拒绝，不返回"部分可用"的候选 |
| 归因是否有据 | 代码 | `evidenceCaseIds` 必须落在本轮观测到的 case 内；存在失败样本时至少引用一条失败 case |
| 变更理由是否完整 | 代码 | 每个被改动字段都要有独立理由，一条笼统理由不覆盖多字段 |
| 预期影响面 | 代码 | 目标 case/rubric 必须在真实集合内，方向只能是 improve/hold/mixed |
| 候选是否重复、是否超出预算 | 代码 | 同内容候选去重；超预算的候选逐条记为拒绝，不静默截断 |
| 改什么、为什么改 | 模型 | 只产出候选内容 |

配套三条工程结论：

1. **拒绝必须留痕**。越界提案本身就是"改坏 harness 未遂"的证据，运营需要看到模型想改什么、被哪条规则拦下；静默过滤会让优化面板永远显示一切正常。
2. **候选 ID 由内容派生**（`experimentId + subagentId + 规范化 spec` 的哈希）。同一份改动重复提案得到同一 ID，绑定与实验对账幂等，"第几轮改了什么"可追溯。
3. **期一候选不进生产**。提案结果只进入离线实验，由 Probe 阶段（FR-6）持久化；工具授权集合取"基线 ∩ 调用方传入"的**交集**，候选只能收窄不能扩权。**人工闸门落在采纳/发布（FR-13/FR-14），不落在「候选进入实验」**——见 §9.2.2 口径修订。

#### 9.2.2 一键编排的人工复核口径修订（2026-11-11 用户决策）

用户拍板「后端一键编排，客户尽量少感知，把引擎做强」。FR-18 的交互由「逐项配置 + 人工复核候选」收敛为「一键发起 + 人工决定采纳」：

| 环节 | 原口径 | 新口径 | 不变的红线 |
| :--- | :--- | :--- | :--- |
| 候选进入实验 | 人工逐条复核后才持久化 | 由 §9.2.1 的代码判定（冻结边界、归因有据、去重、预算）替代；离线实验不读不写生产配置（FR-7、§8.1 批一） | 越界候选整体拒绝，拒绝留痕 |
| 人工确认 | 分散在提案与发布两处 | 只保留在采纳/发布（FR-13/FR-14），服务端回表复核门禁结论 | 任何情况下不得自动覆盖生产配置 |
| 提案输入 | 调用方提供基线轨迹摘要 | 编排器先跑基线实验，从真实 run 生成观测；无失败样本直接给「无需优化」，过半失败判环境故障并留痕 | 不编造失败样本、不把故障当质量问题 |
| 客户可见面 | 任务集、模型、判定、报告逐项操作 | 一次发起 + 阶段进度 + 结论 + 采纳/回滚 + 历史 | 指标明细仍归明鉴（FR-19） |

版本判定【待确认】：按项目映射表 §1 本次视为验收口径调整，暂不升需求版本（仍 v2.0），只改本表覆盖状态；若 PM 认定为需求变更，须按「模块 PRD FR 条目 + 映射表覆盖需求号 + 需求版本号」三处同步升 v2.1。

验证边界【未验证】：编排链路已跑离线单测、API 契约测试，并在本地 v2.7 镜像栈上验证到「迁移到 0067 / backend health / Celery 任务注册 / 三个优化端点与平台运营权限」；但**真实模型一键优化端到端闭环（§11 场景 1/2/3）尚未执行**——ModelScope 配置未落库、未发起编排，明鉴栈也未接入，故不宣称验收。PostgreSQL、Celery broker 与 OCR 已不再是环境缺口（OCR 由自建 `backend/runtimes/ocr_service` 在本地栈实测通过：file/base64 端点真实识别、越权路径 403、backend `_check_available` 通道 200）。

补充修复（2026-11-11）：RSI 链路 11 处日志曾使用 structlog 风格的关键字参数，而项目 `get_logger` 返回标准 `logging.Logger`，生产 `setup_logging(level="INFO")` 启用后会抛 `TypeError` 直接打断实验创建、run 回写、提案与编排；现统一改为 `%s` 位置参数，并在 RSI 组合套件中加入 AST 静态回归防线，禁止再次引入任意日志 kwargs。

补充修复（2026-11-11 晚）：本地镜像栈真实对话「子代理步数预算耗尽炸掉整条对话流」缺陷。v2 的 LangGraph 原生护栏（`HostModelBoundary`，v1 无此机制）本身正确，但 research 子代理跑满 `max_steps` 后 `RuntimeError` 沿父 ToolNode 冒泡，SSE 以「对话失败」终止（实测：股票类提问触发 research 循环搜索，2.5 分钟 16 次模型调用、input tokens 涨到 61.5k 后熔断）。修复两处：① 子代理运行失败/预算耗尽/异常终止降级为 `ok=false` 结构化工具结果（`native_subagents.py`），父模型可基于已有信息收尾；越权、用户主动中断仍向上传播；② 父级自身步数耗尽时（`native_runtime_service.py`）返回友好终态回复而非抛异常。回归测试：子代理预算耗尽降级 + 父级预算耗尽友好终止两项真实 LangGraph 图测试。步数预算上限（子代理默认 5、父级请求 5 调整为 10）维持不变，属产品止损口径。

补充修复（2026-11-11 晚·二）：**RSI 实验执行器从 Legacy 切到 Native**。原先 `SubagentCaseExecutor` 调用 `run_subagent`（Legacy 循环），而生产对话走 Native，两条链路的循环、预算护栏、子代理降级语义都不同——「实验测出来的提升」未必在线上成立，这是优化结论能否迁移的前提。现改为直接装配 Native 子代理运行时，实验与生产共用同一执行内核，唯一差别只剩「不落库」：用进程内快照（`InMemoryCheckpointStore`）而非生产 PostgreSQL 快照，既不产生用户可见会话（FR-7），也不让两次实验互相干扰。同时修正三处：① 候选 `executionStrategy` 现在真正生效（此前 Native 子代理被强制 `react`），计划模式会挂 required-plan 中间件并把 `write_todos` 纳入工具清单；② 执行身份取实验发起人 `created_by`，缺省退化为 `harness:rsi` 而不是借用真实用户；③ 预算耗尽与等待审批不再算成功，分别上报 `budget_exhausted` / `approval_required`，由实验状态机判定。**验证边界**：AST 守卫禁止执行器再引用 `run_subagent`，8 项离线测试覆盖链路与结果映射，全量后端 1215 项通过；**真实模型端到端仍未跑**，不宣称已验收。

### 9.3 集成链路（对齐提示词工程架构 §14 双链路）

```text
离线（期一）：明鉴 Dataset → 实验 Runner → 千智统一 Agent 入口 → 指标/Judge → 明鉴 Experiment → 对比报告
在线（期二）：千智 progress events → AgentTraceExporter → 明鉴 Trace/Span → Dashboard → 退化告警
```

约束沿用既有规划：Exporter 默认关闭、异步、有界队列、超时、熔断、fail-open、幂等、字段级脱敏；两平台不共享数据库、Redis 或 MinIO；千智保留权限与执行状态的最终裁决权。

### 9.4 明鉴承接评测闭环的可行性结论

可行，且是当前最优解：明鉴已具备 Dataset、Experiment、指标对比、LLM-as-a-Judge、在线评估与 Prompt Optimizer 全部所需件；千智技术文档已预留双链路契约与安全约束；"Prompt Optimizer 只修改获准 block、禁止自动覆盖生产 Prompt"的既有约束与本 PRD 半自动采纳边界完全一致。需补齐的工作是：任务集从 agent-scenarios 到明鉴 Dataset 的固化契约、实验 Runner 与千智执行入口的批量对接、Judge 评分口径（rubric）定义。风险点：明鉴本地仓库无可解析 Git HEAD，集成前必须固定镜像与 SDK 版本基线。

#### 9.2.2 实验执行与隔离的实现取舍（2026-11-10 定）

| 问题 | 结论 | 理由 |
| :--- | :--- | :--- |
| 怎么跑 | 执行器直连子代理运行时，`specOverride` 覆盖 system_prompt/工具/步数/策略 | 不建会话即天然满足 FR-7；不必为实验另造一条执行链路 |
| 怎么记账 | 单实验 token 硬上限，超限把剩余 run 标 `skipped/budget_exhausted` | 平台尚无统一配额服务，先保证"不会无上限烧钱"，配额接入后作为外层再加 |
| 怎么取消 | 协作式：排队 run 立即取消，运行中的 run 不打断 | 强行中断会留下半条轨迹和不确定的计费，比"晚结束几秒"更糟 |
| 失败怎么办 | 不自动重试，单条失败如实记 `failed` | 用重试掩盖模型不稳定，会让报告看起来比实际好 |
| 数据放哪 | 独立 `harness_experiments` / `harness_experiment_runs`，只存状态、token、输出片段 | 实验轨迹量大且用户不可见，混进会话表会污染产品数据 |
| 派发失败 | 显式返回 `dispatched=false` | broker 不可用时不能装作"实验在跑" |
| holdout | 建计划默认剔除，需 `includeHoldout` 显式放行 | 防止迭代期偷看留出集，把过拟合当成能力提升 |

**验证状态（不夸大）**：真库已验证建实验→领取→回写→取消→进度→审计全链路；
`SubagentCaseExecutor` 与真实模型/工具的联调尚未执行，FR-5 的"端到端跑通"要等有模型的环境补测。

## 10. 风险与对策

| 风险 | 对策 |
| :--- | :--- |
| 实验成本失控（递归预算 × 候选数 × 任务集规模） | 单实验 token 硬上限、预算显式声明、可取消；**平台缺统一配额服务，发起方配额记账待补**（v2.5 以单实验上限兜底） |
| 对任务集过拟合 | holdout 分离、回归兜底、采纳前人工 diff 审阅 |
| 候选劣化进入生产 | 回归门禁（FR-10）+ 半自动采纳 + revision 一键回滚 + 期二在线监控告警 |
| 提案触碰安全边界 | 冻结边界硬校验（FR-4）+ 明鉴侧冻结约束双保险 |
| 明鉴不可用影响主链 | fail-open：优化功能降级暂停，主链聊天与执行不受影响 |
| 多租户数据混入实验 | 实验数据与生产会话隔离存储（FR-7）；期二用户实验限定本 workspace 数据 |

## 11. 验收场景

1. 运营对 research 子代理发起优化实验：系统生成候选并完成基线/候选对比，报告含指标对照、judge 结论、diff 与成本；运营采纳后生成新 revision 并发布，旧 revision 可一键回滚。
2. 构造故意劣化候选：回归兜底判定不合格，报告明确"不建议采纳"，无任何配置被写入。
3. 提案请求启用未授权工具或修改审批类 PromptBlock：提案被拒绝并给出原因。
4. （期二）工作区管理员对自己的 Agent 发起优化：全程在本 workspace 内执行，成本计入其配额，审计留痕。
5. （期二）Exporter 开启后：明鉴可见脱敏后的真实会话轨迹；关闭或明鉴宕机时，千智主链功能与延迟无感知变化（fail-open）。
6. 明鉴 Experiment 中可回看每轮实验的任务集版本、候选 spec 摘要与评分明细，形成可追溯的改进历史。

## 12. V2 不直接承诺

1. 全自动采纳与自动回滚（期三仅评估白名单内有限自动）。
2. 经验记忆层（期三，依赖长期记忆存储）。
3. workspace 级模型选择与知识库绑定的自动优化。
4. 跨租户/跨 workspace 的经验共享与联合进化。
5. 模型权重、微调、路由模型选型类优化。
6. 用千智自研评测替换明鉴。

## 13. 与现有文档的关系

- 本模块为 V2 新增第 16 号模块，无 V1 独立基线；V1 的"AI 生成子智能体"是本能力在"一次性生成"维度的前身。
- 执行契约与集成细节以[提示词工程架构 §13/§14](../../tech/agent/SYSTEM_PROMPT_ENGINEERING_ARCHITECTURE.md)、[Agent Harness 架构](../../tech/agent/AGENT_HARNESS_ARCHITECTURE.md)为准；本文与其冲突时以技术文档的安全约束为准。
- 评测产品需求与技术设计另见明鉴仓库 `docs/qianzhi-evaluation/`（QIANZHI_EVALUATION_PRD_V1 / TECH_DESIGN_V1 / INTEGRATION_V1）。

## 14. 参考来源

1. Google Cloud AI Research & Northwestern University, *Harness²: Recursive Agent Harnessing for an Open World*, arXiv:2610.14224, 2026-10（开源）。
2. Google RSI 相关研究 *RRSI: Regularized Recursive Self-Improvement of Agent Harnesses*, 2026-09（正则化防退化前作）。
3. 千智明鉴仓库（Opik 2.2.42 全栈）：`D:/AI/MingJian`。
