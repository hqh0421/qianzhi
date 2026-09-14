# 千智项目进度总览

> 文档元数据：文档版本 1.0｜适用产品版本 V2｜状态 当前维护｜更新时间 2026-09-11｜上级入口 [文档总入口](../README.md)

更新时间：2026-09-11

状态：V1 功能与工程基线已封板；后续新增能力和生产化治理统一进入 V2。

## 2026-09-03 Agent 三层架构实施

总目标已按用户要求扩展为接近 LangChain/LangGraph/Deep Agents 的架构、行为与稳定性，当前仍为**进行中**。下列基础改造仅是首阶段，不能代表 99% 对齐；统一实施程度与证据见[长期对齐进度](AGENT_LANGCHAIN_ALIGNMENT_PROGRESS.md)。

- Framework / Runtime / Harness 已从高码工具链规划中独立为全平台基础架构；高码直接复用 Harness。
- 已实现版本化内部定义、可信执行上下文、Runtime 生命周期、主子运行隔离、严格工具注入、Mock 写审批和配置指纹恢复。
- ContextMiddleware 提供宿主授权内容的记忆/Skill 读取和长工具观察归档；没有开放任意本机路径或新的代码执行沙箱。
- 本地回归 101 项、Ruff 与补丁检查通过，见[三层验收记录](../acceptance/AGENT_THREE_LAYER_ACCEPTANCE_2026-09-03.md)。完整 Package/CLI/Git、跨实例生产恢复和供应链治理仍按原 V2 专项推进。
- 后续 A1 生命周期回归累计 105 项通过；A0 已更新三个参考仓库、建立固定上游依赖环境与差分基准。首批八项为五项一致、三项未支持，阶段门禁通过不代表全对齐；最新报告与未完成项统一见专项进度。
- A2 当时提供原生 LangChain/LangGraph 可选高码入口，并完成后端依赖安装及 111 项联合回归；原生路径八项差分为七项一致、一项未支持。该阶段尚未迁移默认链，现已由 Rank 2 默认主链闭环补齐；生产稳定性验收仍未完成，细节见[原生适配](../tech/agent/LANGGRAPH_NATIVE_ADAPTER.md)。
- B1 已接入 PostgreSQL checkpointer、跨进程互斥和工具结果账本/核对审计；本地真实 PostgreSQL 九项故障与事务边界测试通过，联合回归累计 120 项。默认链/共享 session 工具迁移、DB 宕机与长稳仍未完成，见[持久执行方案](../tech/agent/LANGGRAPH_POSTGRES_PERSISTENCE.md)。
- B1 第二批：持久路径落地平台工具事务契约（session_factory 每次调用独立会话、成功提交/失败回滚、业务提交先于账本完成记录，含真实崩溃窗口与回滚验证），真实 PostgreSQL 门禁扩至十三项并隔离到专用数据库 `qianzhi_alignment`，联合回归累计 128 项。默认链运行端点全程持有共享事务的缺陷已登记，修复归入默认链迁移批，见[长期对齐进度](AGENT_LANGCHAIN_ALIGNMENT_PROGRESS.md)。
- A2 第二批：工作区 `ModelConfig`/provider 已可直接适配原生 LangChain 模型，复用平台端点、参数、思考与工具协议；配置指纹绑定 checkpoint。适配及原生入口 6 项、旧 Harness/Runtime 核心 64 项回归通过。平台状态事件映射与默认链迁移仍未完成。
- A2 第三批：原生路径已统一请求内 run/model/tool/approval 事件 envelope、连续序号和成功/审批等待/失败/取消终态，回调与运行结果携带同一事件集；相关原生单测 15 项、旧核心回归 64 项通过。独立事件持久化、跨进程游标重放和默认链迁移仍未完成。
- A2 第四批：租户绑定 `agent_run_events`、复合会话外键、跨进程原子去重、安全元数据白名单、`after` 游标重放 API 和 30 天有界保留任务完成；事件本地回归 9 项、真实 PostgreSQL 跨进程门禁 1 项、Native/模型适配 10 项及相关 Agent 95 项通过，开发库已升至 Alembic 唯一 head `20260906_0059`。Rank 1 后端闭环完成；前端续传随默认链迁移进入 Rank 2。
- Rank 2 第一批：默认 Runtime、子智能体、knowledge/file 直连聊天、自动标题和上下文摘要统一在外部模型等待前结束活动事务，失败事务回滚；默认 Runtime 已通过真实 PostgreSQL `pg_stat_activity` 门禁，不再在模型回调期间保持 `idle in transaction`。原生默认链迁移、工具独立 session 和前端事件续传仍在进行中。
- H02 首批闭环：主智能体已支持对同批只读 `research`/`knowledge` 子任务进行有界异步 fan-out，每个 Worker 使用独立数据库 Session，结果按委派顺序交回主智能体统一验收；写操作、审批、恢复、混合批次和未声明能力保持串行。相关 Agent 回归 49 项和 Ruff 定向检查通过。
- Rank 2 工具事务闭环：默认 `workspace_agent` 与 Workflow Copilot 为每次普通工具或串行子智能体调用创建独立 Session；成功结果提交，失败、异常和审批暂停回滚，所有路径关闭连接。相关 Agent 回归 56 项通过。
- Rank 2 Native 动态工具闭环：LangGraph 适配层已支持 `input_schema_override`，工作区 MCP、动态 HTTP/Skill 和用户工作流工具可保留模型可见 JSON Schema；非对象、开放额外参数或宿主保留字段继续拒绝，schema 变化同步改变 checkpoint binding。Native 相关回归 18 项通过。
- Rank 2 Native 响应兼容闭环：`GraphRunResult` 可投影为现有公共响应，覆盖正文/content blocks、工具调用关联、引用、Token、错误和审批卡片，同时不暴露 checkpoint state；Native 相关回归 19 项通过。
- Rank 2 Native 审批恢复闭环：公共 `approvalId/approvalKeys/approve|reject/feedback` 已适配 Native interrupts；恢复绑定认证 thread 和当前全部审批键，拒绝反馈回灌模型但不执行工具。Native 相关回归 21 项通过。
- Rank 2 Native 只读子智能体闭环：主 Agent 已可按 LangChain `subagents as tools` 模式调用一级只读专业 Agent；子 Agent 只接收有界任务，拥有精确工具白名单和独立 checkpoint thread scope，事件仍归属真实会话，结果由主 Agent 综合。该批完成时副作用审批尚未迁移，现已由下一闭环补齐；递归委派仍未开放。Native 相关回归 28 项、Ruff 与补丁检查通过。
- Rank 2 Native 副作用子智能体审批闭环：父 Agent 可把子 Agent 内部一个或多个工具审批聚合到主会话；聚合 key 绑定父 thread/call、任务及全部子审批键，恢复时重新核对子 checkpoint，再映射批准或拒绝。批准只执行一次，拒绝零执行；父工具重放复用已完成子 checkpoint，不重复副作用；审批编辑、部分批准和递归委派仍未开放。Native 子智能体及相邻回归 35 项通过。
- Rank 2 Native 主链灰度入口闭环：`workspace_agent` 监督路径增加部署级 `legacy|native` 选择器；该批当时默认 Legacy，现已由默认主链闭环切至 Native。Native 组装固定超级 Agent Profile、请求级子 Profile、进程级 PostgreSQL saver、独立工具 Session、持久事件和现有公共响应/审批；后续也已补齐 deferred tools 与真实端点 PostgreSQL 门禁。
- Rank 2 Native deferred tools 闭环：主 Agent 的全部授权动态工具预注册在 ToolNode，但模型初始只见 discovery/子智能体；`load_tool_detail` 成功后由 middleware 从 checkpoint ToolMessage 恢复 allowlist 内精确工具。越权加载名被忽略，Runtime 重建及审批暂停/恢复后可见性保持，完整 Schema、审批和账本继续复用 Native adapter。workspace/Native 联合回归 57 项通过。
- Native middleware tools 前置闭环：Harness 允许上游 Middleware 提供工具，但要求显式列入版本化 Definition，并与宿主/子智能体工具互斥；工具 Schema/描述进入 checkpoint binding。官方 `TodoListMiddleware.write_todos` 已在真实 Native 图中写入持久计划状态，未声明、名称冲突和契约变化恢复均 fail closed；联合回归 57 项通过，Native Plan-and-Execute 的强制完成门禁仍待下一批。
- Native Plan-and-Execute 闭环：基于 LangChain 1.3.18 `TodoListMiddleware` 增加固定 Core 完成门禁；复杂任务首轮只开放计划工具，当前轮成功执行证据才允许完成步骤，错误结果不计证据，已完成步骤冻结，结构性重规划最多一次，未完成计划不能成功结束；新任务隔离旧计划证据，公共审批恢复保留当前计划。Native 相邻联合回归 72 项通过；该批遗留的默认值、真实端点和前端续传现已由后续闭环补齐。
- Native 公共 API/SSE 闭环：同步 `/agents/chat` 修正为提交 `waiting_approval` 可恢复状态；Native model/tool envelope 适配为既有 `step:* / activity` SSE，审批仅在完整公共凭证形成后发布并与 Legacy 去重。后续真实 PostgreSQL 端点门禁发现并修复审批恢复时空 Profile 导致 checkpoint binding 变化的问题；`/chat + /chat/stream + /events + approval resume` 组合测试及 PostgreSQL 17.11 的 13 项持久故障门禁通过。该批当时保留 Legacy 默认，后续已补齐续传和 Native 默认切换。
- Native 前端断线续传闭环：Agent 流正常结束后按 workspace/conversation 推进持久事件游标，异常断流最多三次短时重放最新 run；重叠事件 ID 去重，只有原 `contextKey` 的生成态可合并步骤/活动，正文与审批从持久消息恢复，失败/取消/运行中不伪装成功。TypeScript、Next.js 生产构建、SSE 直连门禁与 7 项相邻状态回归通过；该批当时保留 Legacy 默认，现已由默认主链闭环补齐。
- Native 默认主链与发布回滚闭环：V2 配置、环境示例及 Compose 默认切至 Native；Native schema 缺失/过旧时 API 启动 fail closed，显式 Legacy 回滚完全跳过 Native 存储。后端全量 `844 passed, 4 skipped`，Ruff、前端类型检查、SSE 直连门禁、7 项续传状态回归与 Chromium 工作区聊天主路径通过；生产分阶段真实流量观察和回滚演练仍未执行，不宣称全量生产稳定。
- B2 请求 deadline 首批闭环：Workspace Agent 为每次请求建立可配置的单调时钟 deadline，Legacy/Native 主 Agent、一级子智能体、规划/复核模型和工具调用共享同一 `AbortSignal`，派生执行不能延长预算；到期取消本地等待并以 `aborted / deadline_exceeded` 写入脱敏事件和公共响应。后端全量 `851 passed, 4 skipped`，范围 Ruff 与补丁检查通过；跨实例 worker 取消、租约 fencing、容量排队及已提交外部副作用核对仍属后续批次。
- B2 跨实例所有权第二批闭环：Native 持久层新增 thread/容量双 advisory lock、持久 owner/slot 和单调 fencing token；模型、工具账本及成功终态重复核验所有权，容量满、重复运行和失权均返回稳定公共失败。Alembic 唯一 head 升至 `20260910_0061`，后端全量 `858 passed, 4 skipped`，PostgreSQL 17.11 的 15 项真实多进程/副作用门禁通过；全量门禁同时修复极短 deadline 提前唤醒竞态。任务排队、TTL 接管、数据库网络分区与固定负载仍属后续批次。
- B2 有界背压第三批闭环：容量满时按部署上限短时重试，等待始终服从请求 deadline/取消，超时公共响应携带安全的等待与重试提示；数据库主动终止租约连接时旧 Worker 统一失权，同一 thread 以更高 fencing token 恢复。后端全量 `862 passed, 4 skipped`，PostgreSQL 17.11 真实故障门禁扩至 16 项，修改范围 Ruff、Compose YAML 解析与补丁检查通过；持久公平队列、数据库整体故障、TTL 接管与固定负载仍属后续批次。
- B2 固定负载第四批闭环：新增真实 PostgreSQL 容量基准、硬边界参数、结构门禁、环境/源码哈希和自动 schema 清理。默认 2 槽 × 8 并发 × 5 轮共 40 次尝试，10 次完成、30 次明确拒绝、异常 0，峰值活动租约 2；最新同配置开发机完成吞吐 5.345 次/秒，连接从基线 1 升至峰值 9。后端全量 `866 passed, 4 skipped`，修改范围 Ruff、报告 JSON 与补丁检查通过。结论是持久公平队列进入下一优先级，TTL 暂不引入；该短时单机数据不是生产 SLA。
- B2 持久 admission ticket 第五批首个闭环：新增 `queued/claimed/completed/cancelled/expired` 状态机、租户当前占用较少优先及同负载 FIFO、活动 thread 唯一约束、短事务 claim token、取消/任务过期和 Worker claim 失效重领；旧 token 不能完成。Alembic 唯一 head 升至 `20260911_0062`，0061→0062 真实迁移核对表及 4 个索引；后端全量 `872 passed, 4 skipped`，PostgreSQL 17.11 完整门禁 `17 passed in 191.74s`，Ruff 与补丁检查通过。该批完成时原语尚未接入 Runtime，现已由下一闭环补齐；运行租约 TTL 仍未引入。
- H06 平台环境后端第一批闭环：`harness/backends/platform.py` 新增 `PlatformEnvironmentBackend`，以 reuse-only 方式把注册的 file_* 工具、出站防护联网工具与既有 `QianzhiCodeSandbox` 统一为 Harness 环境接口；文件操作/写入字节/联网次数/代码执行次数按运行在副作用前强制配额，超限返回确定性 Observation，被拒调用不触达底层工具；缺工具或禁用沙箱时构造 fail closed，审批与工具所有权语义继承原始定义。第二批补齐 `run_code` 网络策略只收紧不放大、超限结果对象丢弃治理、6 项真实沙箱集成门禁（双语言/超时/配额/不可达）与原生路径高码示例；单元门禁 13 项、后端全量 `885 passed, 10 skipped`。第三批完成 Runtime 层配额下沉：`AgentToolRegistry.execute` 挂载运行账本在副作用前检查并预留，legacy/原生两条执行链（含子智能体）平台自有工具统一受 `AGENT_ENVIRONMENT_QUOTA_*` 治理（默认关闭，部署显式开启），新增回归 8 项、后端全量 `893 passed, 10 skipped`。第五批补齐配额可观测：legacy/原生响应 `structured.environmentQuota` 与终态事件持久白名单 `environment` 字段暴露每轮消耗与上限（未启用配额不出现字段），新增回归 3 项、后端全量 `896 passed, 14 skipped`。第四批新增 4 项真实沙箱隔离实证门禁：网络收紧 syscall 阻断（含阳性对照）、凭据不泄漏、文件系统掩蔽、被阻断出网映射确定性 Observation 并计配额；H06 升 S2，后端全量 `893 passed, 14 skipped`。多供应商适配矩阵与模板隔离仍待后续批次。
- B2 ticket→lease handoff 第五批第二个闭环：默认 Native Runtime 只领取自身的租户公平队首票据，claim 在有界 handoff 槽内取得 thread/容量锁和 fencing lease 后完成；容量竞争退回，异常/超时/取消清理票据，同 thread 并发不会共享票据。后端全量 `872 passed, 4 skipped`，PostgreSQL 17.11 完整门禁扩至 `18 passed in 198.70s`；新固定负载 40 次中 10 完成、30 拒绝、0 异常，峰值租约 2，数据库连接由预热基线 3 升至峰值 6，等待不再按并发数持有租约连接。公共聊天仍维持容量超时拒绝；用户查询/取消 API、断线等待、多实例持续负载和数据库级故障仍待后续批次。
- Rank 2 第二批：LangChain/LangGraph/PostgreSQL saver 已从可选 extra 提升为正式生产依赖；Alembic `20260906_0060` 固定上游 checkpoint migrations 0..9 及工具账本 schema，API lifespan 统一持有 saver，并在 schema 缺失/过旧时 fail closed。依赖锁、Ruff、补丁检查和开发库升级完成；该批当时未运行测试，默认 `/chat` 切换现已由后续闭环完成。
- Prompt 工程闭环：V2 主提示词与七个内置子智能体最终运行 Prompt 已加入 Manifest 一致性、预算、公共协议和安全不变量强制门禁；子智能体公共协议现纳入最终 Manifest，原生 run 事件记录非正文 hash/字符数。相关回归 71 项、原生回归 15 项通过；真实模型质量评测和优化收益仍未验证。

## 2026-08-24 Agent Harness Phase 1 内部骨架（历史基线）

- 新增 `backend/app/core/agent/harness/`，提供 `create_agent()`、`MockBackend`、基础 middleware
  协议和场景包 loader/runner；首个 `agent-scenarios/forex-assistant/` 用于内部 mock 演示验证。
- Harness 通过 `extra_tools` / `extra_subagents` 复用现有 `AgentRuntime`，不替换 V1 已冻结的
  Framework + Runtime，也不开放子智能体递归。
- 当时仅定义 `before_agent` 基础调用；runtime hooks、skills、memory、permissions、完整评测、
  Workspace/Sandbox backend 和 Agent Package 属于 V2，不作为 V1 封板退出条件。

本文是项目唯一跨模块进度总览。已完成事项只保留最终结论和验收证据，不再维护逐日开发流水；仍在推进的专项才保留独立台账。代码、迁移和测试仍是最终事实来源，跨模块实现摘要见[代码事实基线](../CODE_SYNC_BASELINE.md)。

## 2026-08-28 V2 首批 P0 排期

- P0-1：联网搜索的 URL 获取、详情抓取、结构化错误、确定性动态降级和来源/阶段展示。
- P0-2：Skill 触发与执行稳定性、统一 Run/Step/Event、失败恢复、固定评测集和会话内可观测展示。
- 两项按[统一专项计划](../prd/v2/10-web-and-skill-reliability.md)推进，先建立失败样本、trace 和指标基线，再修复主链并设置发布门禁。
- 超级智能体 RPA 已确认纯SaaS架构：`RPA Skill + 受控Tool + agent-browser RPA Worker + 自托管Steel Browser Runtime`；Playwright保留确定性回放/诊断兜底，Browser Use降为语义自愈备选。V2-B1 已落地内置 `rpa` 子智能体与 `rpa-browser` Skill、`run_browser_task`/`cancel_browser_task` 受控 Tool、固定 `agent-browser 0.33.1` 的轻量 Worker（命令白名单、CDP 主机白名单、逐步导航守卫）和 Steel 会话/`waiting_login`/恢复契约，远程 CDP 跨命令冒烟通过；剩余为真实 Steel Docker 全链冒烟验收与生产网络隔离、持久队列、Profile，详见[RPA 产品规划](../prd/v2/11-super-agent-rpa.md)。

## 1. V1 封板结论

按 [V1 产品范围](../prd/v1/README.md)，当前功能块、数据库迁移、前后端主链、自动化回归和文档已经闭环。场景脚本不再作为退出条件，固定评测集与质量阈值进入 V2。

| 模块 | V1 最终状态 | 封板事实 |
| :--- | :--- | :--- |
| 用户与工作区 | 已完成 | 注册登录、HttpOnly 会话恢复、工作区隔离、邀请轮换/撤销、成员离开和所有权边界已通过真实浏览器验收 |
| Agent 与会话 | 已完成 | 统一超级智能体入口、六领域委派、子 Agent 自适应 ReAct/Plan-and-Execute、会话持久化、审批批准/带建议拒绝与恢复、模糊意图二次确认、用户智能体草稿/修订/发布/停用/试运行与 Binding 已落地 |
| 工作流 | 已完成 | 对话生成与增量编辑、预览确认、基线哈希、Checkpoint、真实运行、显式取消、失败/取消/过期运行重试及 Workflow-as-Tool 已落地 |
| 知识库与 RAG | 已完成 V1 主链 | 上传、解析、索引、检索、问答、引用和 Graph RAG 基础闭环已落地；生产规模与高级质量治理进入 V2 |
| 文件资产 | 已完成 | 工作区文件库、MinIO 隔离、Agent 文件工具、鉴权下载及删除前引用影响确认已落地 |
| 模型与配置 | 已完成 | 模型目录、BYOK 加密、默认模型和停用前引用影响确认已落地 |
| 插件与集成 | 已完成 V1 主链 | 11 个市场配置入口、七家可运行 Connector/MCP、26 个官方动作、动作审批、统一调用 Trace、Registry 安装预览与供应链应用层门禁已落地 |
| 运行与治理 | 已完成 V1 基线 | SSE、Run/Step/Trace、结构化错误、审批恢复、停止与重试体验已落地 |
| 前端重构 | 已完成 | FR-010～FR-080 已验收；知识库四个路由继续作为结构债务，不构成功能缺口 |

## 2. 代码—文档偏移收口

本轮按真实代码重新核对产品、技术和进度文档，已修正以下历史偏移：

- Copilot 持久化审批恢复、数据库预览事务和 Checkpoint 已存在，但旧文档仍标为待补。
- 普通工作流 Run 原缺显式取消与重试，现已补齐服务端 API、状态治理和前端入口。
- 文件删除、模型停用原缺引用影响保护，现已补影响查询、确定性哈希、409 并发门禁和前端确认。
- 插件动作原只有局部成功审计，现已统一记录成功/失败、耗时、错误码、版本和来源，且不保存参数、正文或凭据。
- 动态 HTTP 与 HTTP MCP 工具已补原始 URL 与每次重定向的 SSRF 门禁，默认拒绝非 HTTPS、私网、回环和保留地址。
- 发行包已 stamp 数据库与 ORM 存在索引/注释漂移，迁移 `20260823_0053` 已幂等修复。
- 七家全部真实租户、完整 Agent iteration trace、通用 Credentials、Webhook 和跨实例恢复已从 V1 阻断项移入 V2。
- V2 Agent Harness 独立 PRD 已合并到 Agent SDK 与高码统一规划；Harness 技术文档只保留当前
  代码契约和 V2 缺口，不再复制目标代码、用户故事和竞品内容。
- 根 README 与脚本文档已统一到实际开发端口和目录；启动脚本固定同步锁定的开发依赖，
  ORM/迁移差异由警告升级为启动阻断。

## 3. V1 最终验收证据

- 提交基线：`2d8ff2e feat: close remaining v1 governance gaps`，已推送 `origin/v1`。
- Alembic：单一 head `20260823_0053`；真实 PostgreSQL `upgrade/check/current` 全部通过。
- 后端完整回归：`587 passed, 1 skipped`（含子 Agent 自适应混合执行、双向人工审核、意图确认协议、快速路径升级与动态 MCP 出站门禁）。
- V1 核心验收：`43 passed, 1 skipped`。
- 前端：TypeScript 检查和生产构建通过。
- Playwright：90 个 API/模型/静态契约用例通过；关键交互串行回归 7/7 通过；真实平台注册与核心模块 2/2 通过；成员生命周期与权限边界 3/3 通过。
- 视觉基线在本机 Chrome 版本下存在约 1% 的抗锯齿像素差异，不代表布局或功能回归，未为浏览器渲染差异覆盖基线图。

## 4. V2 统一承接项

以下内容不再散落为 V1“未完成”，统一按 [V2 产品规划](../prd/v2/README.md) 管理：

| 领域 | V2 承接范围 | 当前维护入口 |
| :--- | :--- | :--- |
| 平台整体安全 | 零信任、身份与租户隔离、KMS信封加密、Secret治理、运行时/网络隔离、安全审计、供应链与事件响应；SEC-P0未通过前阻断多租户生产发布 | [安全产品规划](../prd/v2/12-platform-security.md)、[整体安全技术架构](../tech/platform/PLATFORM_SECURITY_ARCHITECTURE.md) |
| 身份与权限 | 企业组织、SSO/SCIM/MFA、自定义 RBAC、服务账号、完整 IDOR 与安全运营 | [用户管理台账](USER_MANAGEMENT_PROGRESS.md) |
| Agent | Skill 触发/执行稳定性与可观测展示、固定评测集与阈值、完整 iteration trace、运行链路后端落库、会话历史恢复与运行日志溯源、统一 lifecycle、长任务恢复和高码开发 | [V2 首批 P0](../prd/v2/10-web-and-skill-reliability.md)、[V2 生产运行与治理](../prd/v2/08-production-governance.md)、[V2 Agent 高码开发](../prd/v2/09-agent-code-development.md)、[附件 QA 台账](AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md) |
| 工作流 | 持久队列、跨实例恢复、完整 revision、事务补偿、企业审批、触发器、压测与灰度 | [工作流生产化台账](WORKFLOW_PRODUCTION_PROGRESS.md) |
| 知识与文件 | 大文件流式处理、异步预解析、页码引用、生产规模验证、多模态和生命周期治理 | [RAG 台账](RAG_PROGRESS.md)、[Graph RAG 台账](GRAPH_RAG_PROGRESS.md) |
| 插件与连接器 | 七家真实租户全覆盖、其余四家运行接入、Webhook、通用 Credentials、资源级 Grant、CI/HSM/KMS、SBOM 与独立扫描 | [V2 产品规划](../prd/v2/README.md)、[生产治理](../prd/v2/08-production-governance.md) |
| 动态网页与 RPA | P0 修复 URL 获取与详情 fetch；V2-B 建设超级智能体 Browser Task、确定性回放、语义自愈、审批和登录态治理 | [V2 首批 P0](../prd/v2/10-web-and-skill-reliability.md)、[RPA 产品规划](../prd/v2/11-super-agent-rpa.md)、[动态页面抓取台账](DYNAMIC_PAGE_CRAWLING_PROGRESS.md) |
| 平台治理 | 队列、限流、SLO、告警、备份恢复、故障演练和标准化私有化交付 | [生产治理](../prd/v2/08-production-governance.md) |

## 5. 当前仍保留的专项台账

专项台账仅用于尚未完成、需要持续记录验收证据的工作：

- [用户管理](USER_MANAGEMENT_PROGRESS.md)
- [工作流生产化](WORKFLOW_PRODUCTION_PROGRESS.md)
- [RAG](RAG_PROGRESS.md)
- [Graph RAG 与知识图谱](GRAPH_RAG_PROGRESS.md)
- [Agent 附件 QA](AGENT_ATTACHMENT_QA_OPTIMIZATION_PROGRESS.md)
- [动态页面抓取](DYNAMIC_PAGE_CRAWLING_PROGRESS.md)

已完成的通用后端、V1 插件市场和旧 Copilot 场景清单不再保留独立进度文档；实现设计归入 `doc/tech/`，产品边界归入 `doc/prd/`，最终状态归入本文。

## 6. 维护规则

1. 已完成能力只更新本文的模块结论、代码事实基线及对应产品/技术文档，不新增逐日进度流水。
2. 只有存在明确未完成范围、验收条件和责任边界的专项才建立独立台账。
3. 专项完成后，将最终结论与仍需承接的下一版本事项合并到本文，然后删除专项台账及全部引用。
4. 产品文档定义“做什么和版本边界”，技术文档定义“如何实现和约束”，进度文档只回答“当前是否完成、证据和下一步”。
5. 文档与实现冲突时，以代码、迁移、自动化测试和[代码事实基线](../CODE_SYNC_BASELINE.md)为准。
