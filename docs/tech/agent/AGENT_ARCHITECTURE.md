# 千智 Agent 总体架构

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档版本 3.0｜适用版本：历史 V2（V3 待专项复核）｜状态：规范性主架构｜更新时间：2026-09-10｜上级入口：[技术架构总入口](../README.md)

本文是 Agent 大模块唯一规范性主架构。它定义固定 Core、灵活 Profile、执行模式和强制治理边界；代码映射与迁移细节见[Agent 实现说明](AGENT_TECH_IMPLEMENTATION.md)，三层内部职责见[三层架构](AGENT_THREE_LAYER_ARCHITECTURE.md)。

对应产品范围：[V2 产品规划](../../prd/modules/README.md#执行范式与约束)。当前完成度：[项目进度总览](../../progress/PROJECT_STATUS.md)。

## 1. V2 架构决策

千智 V2 采用“固定 Agent Core + 灵活 Profile”。所有正式 Agent 复用同一套执行内核，领域和场景差异通过声明式 Profile 及其引用的能力表达。

V2 不实现 AI OS、Managed VM、Desktop Edge Runtime 或通用 Computer Runtime。Browser RPA 是受控工具能力，不把远期 AI OS 设想写入当前 Core。

## 2. 核心概念

| 概念 | 定义 | 不负责 |
| :--- | :--- | :--- |
| Agent Core | 稳定的定义、执行和治理内核 | 行业内容和具体业务流程 |
| Profile | 某类 Agent 的运行配置和能力组合 | 自己实现 Tool Loop 或绕过 Runtime |
| Skill | 可渐进读取的知识、指令和可选执行资源 | 持有平台权限或秘密 |
| Tool | 具有结构化输入输出和授权边界的动作 | 自行决定任务完成或扩大权限 |
| Workflow | 版本化、确定性的执行图 | 代替 Profile 定义 Agent 身份 |
| Task | 用户或系统提交的目标及约束 | 保存完整运行历史 |
| Session | 多轮交互和资源上下文边界 | 代替 Run 的执行状态 |
| Run | 一次可追踪、可暂停和恢复的执行实例 | 跨版本静默复用状态 |
| State | Run 的结构化当前状态和检查点 | 保存明文凭据 |
| Memory | 经策略允许的跨轮或跨会话信息 | 自动获得工具权限 |
| Policy | 允许、审批、拒绝和预算约束 | 仅靠 Prompt 执行 |

## 3. 固定 Agent Core

Core 必须稳定提供：

```text
Agent Core
├── Definition：Agent/Profile/Tool/Model 引用与版本
├── Lifecycle：开始、模型、工具、结束、取消、失败
├── Execution：direct、react、plan-and-execute、workflow
├── State：运行状态、checkpoint、resume、幂等上下文
├── Governance：permission、approval、budget、sandbox
├── Context：session、memory、skill、resource、artifact
├── Composition：tool、subagent、workflow
└── Observability：event、trace、usage、evaluation
```

Core 的逻辑职责采用 Harness → Framework → Runtime：

- Harness 解析定义并组装 Profile、上下文、Skills、Tools、子智能体和 Middleware。
- Framework 定义可版本化契约、执行上下文、事件/结果协议以及 Tool/Model/Middleware 接口。
- Runtime 驱动真实生命周期、模型和工具调用、状态、审批、取消与恢复。

Middleware 可以扩展状态、模型边界和受控工具，但不获得隐式能力。Middleware-owned tool 必须显式进入版本化 Definition，与宿主工具和子智能体名称互斥，其 Schema/描述参与状态兼容指纹；Profile 移除或修改 Middleware 后，旧 checkpoint 必须拒绝误恢复。

三层是职责边界，不要求物理代码完全分成三个包，也不允许形成第二套生产执行记录。

## 4. 灵活 Profile

Profile 是场景运行配置，不是固定 Workflow。建议的规范模型为：

```text
AgentProfile
├── identity / instructions
├── model_roles
├── tools / skills / subagents
├── context_providers
├── state_schema / memory_policy
├── execution_policy
├── permission_policy
├── workflow_templates
└── evaluation_rules
```

### 4.1 组合与继承

- Profile 必须引用版本化能力，不内嵌 executor、数据库会话或凭据。
- 支持从基础 Profile 继承，但最终运行前必须解析为不可变快照。
- 子 Profile 只能在宿主授权范围内收紧或选择能力，不能借继承扩大工作区权限。
- 多重组合发生冲突时必须明确失败；禁止依赖加载顺序静默覆盖安全策略。
- 运行记录保存 Profile 版本和解析后配置指纹，恢复时验证兼容性。

### 4.2 Profile 与其他对象

- Profile 决定 Agent 是什么以及默认如何工作。
- Skill 决定它掌握哪些可复用方法和知识。
- Tool 决定它可以操作什么。
- Workflow 决定某个确定性任务如何执行。
- Policy 决定哪些动作允许、需要审批或拒绝。

## 5. 执行模式

Runtime 支持统一协议下的多种执行策略：

| 模式 | 适用任务 | 核心语义 |
| :--- | :--- | :--- |
| Direct | 单一、明确、低风险操作 | 无额外 Agent Loop，直接调用受控工具 |
| ReAct | 短任务、需要根据观察继续决策 | 模型—工具—观察循环 |
| Plan-and-Execute | 多阶段、强依赖、复杂验收 | 独立计划、逐步执行、有限重规划 |
| Workflow | 重复、稳定、可审计流程 | 版本化 DAG/状态机确定性执行 |

执行策略可以由 Profile 提供默认值，由可信调用方在允许范围内覆盖。策略选择不得改变工具授权范围。当前路由算法和实现状态属于实现说明，不在本文复制。

Native Plan-and-Execute 复用官方 Todo/Planning middleware 的持久状态，但完成权属于固定 Core：新任务必须先建立计划才开放执行工具；计划未全部完成、缺少成功工具证据或超出有限重规划预算时不得返回成功。Profile 只负责选择 `auto/react/plan_and_execute`，不能关闭这些完成门禁。具体状态机见[原生 LangGraph 适配](NATIVE_GRAPH_RUNTIME.md#native-plan-and-execute-完成门禁)。

## 6. Agent 拓扑与能力所有权

超级智能体是统一产品入口和最终交付责任主体；专业子智能体拥有领域内部工具；工作流局部编排器只处理当前工作流上下文。所有角色复用 Core，但拥有不同 Profile 和工具白名单。

能力所有权遵守：

1. 主 Agent 只获得跨领域协调所需的最小入口。
2. 领域内部工具归对应专业 Agent 或 Workflow 所有。
3. 开放网络、文件写入、外部写操作和 RPA 必须有独立策略与审批边界。
4. 动态发现只能发现调用方原本有权使用的能力，不能扩大授权。
5. 子智能体默认只允许一级委派；递归组合必须另行定义深度、预算和循环检测。

当前具体主/子 Agent 清单、快速路径和工具名见[Agent 实现说明](AGENT_TECH_IMPLEMENTATION.md)，避免把易变实现固化在总架构中。

### 6.1 Supervisor–Workers 异步并发契约

多领域任务采用 Supervisor–Workers：主智能体拆分任务、判断依赖、授权执行、汇总结果并完成最终验收；子智能体只执行收到的有界任务，不拥有主流程推进权。该模式对齐 LangGraph Orchestrator–Worker 的“动态分发—独立 Worker 状态—统一聚合—主节点综合”语义。

并发不是子智能体的默认权利，而是 Runtime 的受控调度能力：

1. 只有同一阶段、彼此独立、声明为 `read_only` 的子智能体调用可以异步并发；当前首批开放 `research` 与 `knowledge`。
2. 每个并发 Worker 使用独立数据库 Session 和独立短期上下文；不得并发共享可变 Session、Workflow Preview 或块 ID 映射。
3. Runtime 使用请求级 `max_parallel_tools` 作为 fan-out 上限；结果按原始委派顺序回灌，单个 Worker 失败不取消其他 Worker。
4. 混合普通工具、写操作、审批、恢复、存在前后依赖或未显式声明并发安全的批次一律串行。
5. 子智能体结果只作为 Observation 返回；主智能体负责冲突判断、补充委派、降级、最终验收和用户交付。
6. V2 仍禁止子智能体递归创建子智能体，避免预算、权限与循环失控。

原生 LangGraph 路径已落地一级专业子智能体：专业 Agent 作为主 Agent 的工具运行，只接收有界任务，使用独立 checkpoint thread scope，结果回到主 Agent 综合；真实 conversation 身份继续用于事件归属。带副作用子智能体产生的工具审批通过父线程聚合中断呈现和恢复，批准/拒绝绑定当前全部子审批项；审批编辑、部分批准和递归委派仍未开放，具体边界见[原生适配](NATIVE_GRAPH_RUNTIME.md)。

当前代码级字段、调度判断与测试证据见[Agent 实现说明](AGENT_TECH_IMPLEMENTATION.md)。Native Runtime 已用持久 admission ticket 完成短事务入队、租户公平领取、取消/过期、领取失效恢复及 claim→thread/容量 lease 交接；等待不持有运行租约连接，固定负载的连接峰值也已回归。用户范围 API/前端、优先级与跨实例故障治理仍属于 B2 后续批次，不由本地异步 fan-out 或延长等待上限替代。

### 6.2 请求级共享执行预算

一次用户请求只创建一个可信 `AbortSignal` 和单调时钟 deadline。主 Agent、一级子智能体、规划/复核模型以及普通工具调用共享同一截止时间；派生上下文只能继承或缩短预算，不能重新计时或延长。Core 必须在所有长等待边界同时监听业务调用与取消信号，到期后取消本地任务并返回稳定的 `aborted / deadline_exceeded`，而不是让 Profile 自行决定超时语义。

这项约束不承诺撤销已经提交的外部副作用。写工具仍必须使用幂等键、事务账本或人工核对；基于 TTL 的强制接管、外部系统 fencing 和持久优先级队列属于 B2 后续批次。

V2 默认主链采用 Native Runtime，并保留进程级显式 Legacy 回滚开关，不做单请求静默回退：两者都消费同一固定 Profile 和公共产品协议，但 checkpoint 状态不混用。Native 能力或启动门禁未满足时明确失败；灰度异常由部署配置整体回滚，避免一次会话在两套执行状态之间漂移。发布细节见[Workspace 主链灰度](NATIVE_GRAPH_RUNTIME.md#workspace-主链灰度)。

动态工具遵循“宿主预注册执行能力、模型按需获得可见 Schema”的双层边界。Profile 与授权决定最大可执行集合；模型首轮只看 discovery 和稳定入口，只有 checkpoint 中存在成功加载记录的 allowlist 工具才在后续轮次可见。可见性 middleware 不能注册新工具或扩大宿主授权。

## 7. 状态、恢复与副作用

- Task、Session 与 Run 使用独立标识；恢复必须绑定原工作区、用户、会话、定义版本和配置指纹。
- 状态检查点记录计划、步骤、观察、工具结果引用、审批状态和 Middleware 状态。
- 审批必须发生在工具名称和参数最终确定之后、真实副作用之前。
- 已完成的副作用不得因为格式纠错或模型重试而整体重放。
- Checkpoint 不等于外部事务回滚；写操作仍需幂等键、补偿或业务事务。
- 默认 Runtime 的每次工具或串行子智能体调用使用独立数据库 Session：成功结果提交，失败、异常和等待审批回滚；模型等待与主会话状态不得占用该工具事务。只读并发 Worker 始终回滚并关闭独立 Session。
- 不兼容或缺失状态必须明确失败，不能静默开始新 Run。
- Native 持久运行必须先获得 thread 所有权和平台容量槽；每次接管生成单调 fencing token，模型边界、工具账本提交和成功终态都必须核验当前 token。
- 旧 Worker、重复恢复或失去数据库连接的 Worker 不得继续提交成功。容量已满、会话运行中和租约失效必须投影为稳定公共错误，不允许静默换实例继续。
- 容量等待必须有部署级硬上限并服从更早的请求 deadline/取消信号；Core 禁止无限排队，Profile 不能扩大等待时间。
- 持久排队只能通过 Core 定义的 admission ticket 状态机：同一 thread 最多一个活动票据，领取以不可伪造 token 绑定 Worker，过期领取可重新分配，旧 token 不能完成票据；票据 claim TTL 只保护调度交接，绝不是运行租约 TTL。

## 8. 安全与治理不变量

1. Profile、Prompt、Skill 和 Middleware 不能绕过 Runtime 与工具入口的硬权限。
2. 凭据只通过受控引用解析，不进入 Agent Definition、Profile 或明文 Trace。
3. 每次运行隔离上下文和可变状态，禁止共享 Runtime 实例保存单次任务数据。
4. 模型可见工具集合与真实可执行授权必须分别校验。
5. 高风险工具支持 allow / approval / deny，并记录决策与实际执行身份。
6. 所有执行模式输出统一事件、Trace、用量、错误和终态。
7. Native 或兼容 Runtime 的内部状态不得直接成为产品 API；必须投影到统一公共响应，并保留恢复所需的不透明标识。
8. 恢复、取消、失败和等待审批都是正式生命周期终态或暂停态，不能伪装为成功。
9. 自定义 Agent 只能引用已发布并绑定到当前工作区的能力快照。
10. Profile 和子智能体不得重置请求 deadline；超时、用户取消和宿主取消都由 Core 映射为统一终态并保留可信原因。

## 9. 技术文档分工

| 细节主题 | 唯一文件 |
| :--- | :--- |
| 当前代码、路由、工具所有权和迁移 | [AGENT_TECH_IMPLEMENTATION.md](AGENT_TECH_IMPLEMENTATION.md) |
| Harness / Framework / Runtime 职责 | [AGENT_THREE_LAYER_ARCHITECTURE.md](AGENT_THREE_LAYER_ARCHITECTURE.md) |
| Harness、高码入口和上下文组装 | [AGENT_HARNESS_ARCHITECTURE.md](AGENT_HARNESS_ARCHITECTURE.md) |
| 会话、并发和消息 | [CONVERSATION_SYSTEM.md](CONVERSATION_SYSTEM.md) |
| Prompt 组装、版本与评测 | [SYSTEM_PROMPT_ENGINEERING_ARCHITECTURE.md](SYSTEM_PROMPT_ENGINEERING_ARCHITECTURE.md) |
| Agent 生成、草稿和发布 | [AI_AGENT_GENERATION_ARCHITECTURE.md](AI_AGENT_GENERATION_ARCHITECTURE.md) |
| Browser RPA | [SUPER_AGENT_RPA_ARCHITECTURE.md](SUPER_AGENT_RPA_ARCHITECTURE.md) |
| LangGraph 可选适配 | [NATIVE_GRAPH_RUNTIME.md](NATIVE_GRAPH_RUNTIME.md) |
| 外部框架比较 | [AGENT_FRAMEWORK_COMPARISON.md](AGENT_FRAMEWORK_COMPARISON.md) |

## 10. 架构变更门禁

以下变化必须按架构变更处理：修改 Core/Profile 边界；新增生产执行内核；改变审批顺序、恢复身份约束或工具授权；允许递归委派；改变 Task/Session/Run 语义；将 AI OS 远期能力纳入 V2。

变更必须同步产品主文件、本文、实现说明、对应矩阵、代码事实、进度台账和回归测试，并说明兼容与回滚策略。
