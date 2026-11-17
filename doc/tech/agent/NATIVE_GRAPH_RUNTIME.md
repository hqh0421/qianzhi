# LangChain / LangGraph 原生高码适配

> 2026-09-10｜状态：Native 已成为 V2 `workspace_agent` 默认 Runtime；平台 ModelConfig/provider、持久事件、子智能体与强制 Plan-and-Execute 契约已接入，Legacy 仅作显式部署回滚。
>
> **⚠️ 已过时（2026-11-17，18/FR-1）**：本文描述的「`create_native_agent()` 直接使用 LangChain `create_agent()` 与 LangGraph 编译图」形态已随内核零上游收口（Phase 1b/2/4/5，commit `86d3b3f3`）失效——执行循环、消息、模型契约、checkpoint、挂起恢复均已自研（`app/core/agent/engine/`，见[内核稳定性路线](AGENT_KERNEL_STABILITY_ROADMAP.md)）。本文保留作历史形态参考，待按新内核重写（模块 18 FR-1 后置子项）。

`create_native_agent()` 直接使用 LangChain `create_agent()` 与 LangGraph 编译图，避免重新实现 wrap、图状态和检查点历史。现有 `create_agent()` 继续提供平台当前行为；两者的结果及恢复协议目前不同，不能当作无缝替换。迁移目标仍是统一执行路径，先守住工具所有权、身份、审批与状态迁移边界。

## 职责和代码入口

| 层 | 当前实现 | 所有权 |
| --- | --- | --- |
| Framework | `backend/app/core/agent/framework/host_tools.py`、`model_adapter.py`、`deferred_tools.py` | 适配 StructuredTool 与工作区模型，并按 checkpoint 加载记录收窄每轮模型可见工具 |
| Runtime | `backend/app/core/agent/graph_runtime.py` | 原生图执行、上下文绑定、审批恢复、失败任务重试、取消、模型预算、历史读取 |
| Harness | `backend/app/core/agent/graph_builder.py` | 从版本化定义与宿主提供的模型、工具、checkpointer、middleware 组装原生执行对象 |
| Subagent adapter | `backend/app/core/agent/framework/native_subagents.py` | 把一级只读专业 Agent 编译为主 Agent 可调用的隔离 StructuredTool |

LangChain 1.3.18、LangGraph 1.2.11、`langgraph-checkpoint-postgres` 3.1.2 与 psycopg 3 已从可选 extra 提升为后端正式生产依赖。完整 lock 固定版本，既有生产镜像的 `uv sync --frozen --no-dev` 会直接安装。Deep Agents 仍只安装在独立评测环境，未声称其完整后端依赖与能力已接入。

## 使用

仓库根目录安装：

```powershell
uv sync --frozen --project backend --extra dev --extra langchain
```

从 backend 运行[离线示例](../../../backend/examples/graph_harness.py)：

```powershell
.venv/Scripts/python.exe -m examples.graph_harness
```

高码宿主调用：

```python
from app.core.agent.harness import create_native_agent

agent = create_native_agent(
    definition, model_config=workspace_model_config, tools=host_tools,
    checkpointer=host_checkpointer, revision="agent-code-v1",
    middleware=trusted_langchain_middleware,
)
result = await agent.run(messages, context=authenticated_context)
if result.status == "waiting_approval":
    # 宿主展示 result.interrupts，等待真实用户选择；不自动批准。
    result = await agent.resume(decisions_by_interrupt_id, context=authenticated_context)
history = await agent.history(context=authenticated_context)
# 模型等节点失败且没有待审批项时，宿主可显式重试：
result = await agent.retry(context=authenticated_context)
```

### Workspace 主链灰度

`workspace_agent` 使用进程级运行时选择器。V2 默认 `AGENT_RUNTIME_BACKEND=native`，监督路径按请求组装固定超级 Agent Profile、请求级专业子 Profile、直接 discovery tools、进程级 PostgreSQL saver、独立工具 Session、持久事件与公共响应。审批恢复继续使用现有 `approvalId/approvedToolCallKeys/approvalDecision/approvalFeedback`，不新增产品 API。

Native 模式当前接受 `react|plan_and_execute + risk_only + 显式 ModelConfig`；身份不完整、策略未知或契约缺失时请求 fail closed，不在同一请求中静默回落 Legacy。Native 进程启动时必须成功打开并校验 LangGraph PostgreSQL schema，缺失或过旧会阻止 API 就绪；显式 `AGENT_RUNTIME_BACKEND=legacy` 则完全跳过 Native 持久资源，使存储故障时的回滚路径不被同一故障阻断。两套 Runtime 的 checkpoint 不混用。

#### 默认切换发布门禁

本次属于兼容公共 API 的 Minor 变更，采用部署级 Feature Flag + 分阶段放量：已有生产组先显式固定 `legacy`，再按“内部/白名单 → 5%–10% → 50% → 全量”逐组改为 `native`；新部署或未配置环境使用 V2 默认 Native。每阶段至少核对启动就绪、聊天成功率、等待审批/恢复、SSE 中断恢复、错误率和 p95 延迟，未达到部署基线不得继续放量。

回滚动作固定为把目标部署的 `AGENT_RUNTIME_BACKEND` 改为 `legacy` 并重启 API；发生 P0 授权/跨租户问题、无法恢复的审批或 checkpoint 错误、错误率超过 1%、p95 超过既有基线两倍时立即回滚。回滚后新请求走 Legacy，Native checkpoint 原样保留但不由 Legacy 读取；禁止同一请求自动降级。

发布前检查项：

- [x] 默认配置、环境示例和 Compose 传递均为 Native，Legacy 值仍可显式选择。
- [x] Native schema 不可用时启动 fail closed；Legacy 模式不连接 Native 存储。
- [x] Native/Legacy 选择器、公共响应、审批恢复和事件重放的自动化回归通过。
- [x] Chromium + Next.js 的工作区聊天主路径验证公共 SSE 请求、正文和成功终态。
- [ ] 生产灰度各阶段的真实流量指标、24 小时观察和回滚演练；未完成前不声明全量生产稳定。

### 主 Agent deferred tools

Native 主 Agent 对齐现有 `search_tools → load_tool_detail → 精确调用` 协议。所有宿主授权的 deferred tools 在 ToolNode 注册，以保证加载后可执行；`DeferredToolMiddleware` 在每次模型调用前收窄模型可见集合：首轮仅暴露子智能体和 discovery tools，之后只加入成功 `load_tool_detail` ToolMessage 的 `data.loadedNames` 中、且同时属于宿主 deferred allowlist 的名称。模型或工具结果声明的越权名称会被忽略。

已加载集合不保存在 Python 实例或进程缓存中，而是从 checkpoint messages 重建。因此审批暂停、进程切换和恢复仍得到同一工具视图；工具完整 Schema、宿主身份注入、审批和执行账本继续由既有 Native adapter 负责。middleware 只控制模型可见性，不能扩大 ToolNode 的注册范围或宿主授权。

### Native Plan-and-Execute 完成门禁

复杂任务由现有确定性策略选择器进入 `plan_and_execute`。Harness 要求该模式精确装配一个 `RequiredPlanMiddleware`；普通 ReAct 禁止误装。它复用 LangChain 1.3.18 的 `TodoListMiddleware`、`PlanningState` 和 `write_todos` Command 语义，同时由固定 Core 增加以下不可由 Profile 绕过的约束：

1. 每个新用户任务记录本轮消息起点；旧任务的 todo 和工具结果不能成为新任务计划或完成证据。审批/中断恢复不创建新任务，因此继续使用原计划。
2. 本轮首次成功写入计划前，模型只看到 `write_todos`，不能提前调用宿主、子智能体或 deferred tools；初始计划为 1–8 个唯一非空步骤，恰有一个 `in_progress`，且没有伪造的 `completed`。
3. 完成步骤只接受本轮、上次成功计划更新之后的成功非规划 ToolMessage；`status=error` 或宿主结果 `ok=false` 不算证据，一条成功结果最多完成一个步骤。已完成步骤不可删除、改名或重新打开。
4. 未完成计划必须保持一个当前步骤；结构性修改只允许作用于未完成部分且整轮最多一次。第二次结构性重规划返回工具错误，模型只能沿用有效计划或如实失败。
5. 模型无工具调用准备结束时，Core 检查本轮已建立计划、全部 todo 已完成且存在成功执行证据；任一条件不满足即失败，不把流畅文本投影为成功响应。

计划状态、重规划次数和本轮边界均进入 LangGraph checkpoint；Middleware 配置进入 binding fingerprint，变更后旧 checkpoint fail closed。工作区 Native 组装把 `write_todos` 作为 middleware-owned upfront tool，与宿主/子智能体工具继续做名称互斥和 Definition 精确匹配。该闭环验证的是确定性执行契约，不代表模型规划质量、真实供应商效果或默认链生产发布已经完成。

宿主可传现有工作区 `model_config`，适配器会复用平台 provider、端点、运行参数、思考配置与工具调用协议；也可继续显式传入原生 LangChain `model`，二者必须且只能提供一个。模型配置（包括凭据轮换）的非明文指纹会进入 checkpoint binding，配置改变后拒绝误恢复旧状态。当前 bridge 为异步实现，支持 `ainvoke`/`astream`，不提供同步调用和 stop sequence。`checkpointer` 必须显式提供，示例采用 InMemorySaver。Core 保留原生消息、状态与 interrupts；现有 API 通过 `map_native_run_response()` 投影为统一公共响应，不直接暴露 checkpoint state。当前支持 `react`、`function_calling`，以及强制装配计划门禁的 `plan_and_execute`；`single_turn` 和缺少对应契约的模式明确拒绝。

## 公共响应兼容层

`core/agent/native_response.py` 按 LangChain 标准消息契约，从 `AIMessage.tool_calls` 与配对的 `ToolMessage.tool_call_id` 重建有序工具调用，从 `AIMessage.usage_metadata` 汇总 Token，并兼容文本 content blocks；工具结果继续复用现有 Citation 提取规则。

审批中断映射成现有 `approvalRequests` 卡片字段，同时保留 Native thread、run 与 interrupt IDs，供后续 Native resume 路由使用。映射层只输出公共响应字段，不复制 graph state 或 checkpoint。该层只解决响应协议；Native resume 入口接通前不得单独开启默认链灰度。

`GraphRuntime.resume_public()` 已把现有 `approvalId + approvalKeys + decision + feedback` 转成 Native interrupt decisions。`approvalId` 必须等于当前认证 workspace/conversation/actor 推导出的 thread 标识；批准时客户端 keys 必须与当前全部 pending calls 精确一致。拒绝无需伪造批准 key，反馈进入拒绝 ToolMessage 供模型重新规划，真实工具不会执行。底层 `resume()` 仍保留给可信高码宿主。

## Supervisor 与一级子智能体

原生路径按照 LangChain `subagents as tools` 模式把专业 Agent 暴露给主 Agent：主 Agent 保持任务推进和最终交付权，只向子智能体传递有界 `task`，子智能体在独立短期上下文中运行，并把最终摘要作为工具 Observation 返回主 Agent。子智能体不直接面向用户，也不能接管主会话。

一级子智能体构建时要求名称与主 Agent Definition 工具清单完全一致，内部工具也必须从宿主 Registry 精确解析；缺失工具和递归子智能体 fail closed。每次调用从父 thread、工具 call ID、子智能体名称和任务内容派生稳定 `thread_scope_id`，因此父子 checkpoint 隔离，父运行恢复后仍能定位同一个子 checkpoint，同一 call ID 被错误复用于其他任务时也不会串用结果；事件继续保留真实 `conversation_id`，确保租户归属、重放和外键不被伪造的子会话标识破坏。

带副作用子智能体的审批采用父线程聚合中断：子 Agent 先停在自己的一个或多个工具 interrupts；父 Agent 将实际子工具和参数投影到主会话，但只暴露一个绑定父 thread、父 call ID、任务和全部子审批键的聚合 key。用户批准或拒绝后，父工具重放会重新核对子 checkpoint 和聚合 key，再将同一决定映射回当前全部子 interrupts。批准执行一次，拒绝不执行真实工具，客户端不能指定内部 interrupt ID；若子 Agent 已完成但父工具结果尚未落 checkpoint，重放直接复用子结果，不重新触发副作用。当前仍不包含审批编辑、部分批准、递归委派或跨实例 fan-out。

## 运行事件与持久重放

原生 Runtime 通过 `AgentExecutionContext.progress_callback` 发出统一 `NativeAgentEvent`，同时在 `GraphRunResult.events` 返回同一批不可变事件。每次 run/resume/retry 使用独立 `run_id`，`sequence` 从 1 连续递增：

- `run`：固定以 `started/running` 开始，且只产生一个 `completed` 终态；终态映射为 `succeeded`、`waiting_approval`、`failed` 或 `aborted`。
- `model`：每次模型调用发出 started/completed，记录本次累计 attempt；模型异常映射为 failed。
- `approval`：工具中断前发出 required/waiting_approval，不包含模型不可见的宿主身份和密钥。
- `tool`：实际执行才发出 started/completed；工具结果的 `ok=false` 映射为 failed。

宿主需要持久观测时，为执行上下文注入 `PostgresAgentEventStore(session_factory.get_session_maker())`。Runtime 会先等待独立短事务写入 `agent_run_events`，再投递 `progress_callback`；同一 `run_id + sequence` 由唯一约束和 `ON CONFLICT DO NOTHING` 原子去重。持久层采用字段白名单，不保存原始 Prompt、工具正文、凭据或审批密钥。

客户端通过 `GET /api/v1/agents/events?conversationId=<id>&after=<event-id>&limit=<n>` 重放。接口复用工作区身份和 `workflow.run` 权限，先校验会话归属，再按数据库事件 ID 升序分页；数据库复合外键同时约束 `conversation_id + workspace_id`。两个独立进程的重复写入、跨连接分页、跨租户拒绝和字段脱敏已通过真实 PostgreSQL 门禁。默认 30 天的有界清理由应用生命周期任务执行，并通过 `FOR UPDATE SKIP LOCKED` 支持多实例协作。前端已按 workspace/conversation 保存高水位并在异常断流后做最多三次有界重放；正文和审批仍从持久会话消息恢复，不能以 checkpoint history 替代。

公共 `/agents/chat/stream` 不直接暴露内部 envelope：`model started/completed` 与 `tool started/completed` 被适配为现有 `step:*`、`activity` 事件，正文继续使用 `chunk`，终态继续使用 `done`。内部 `approval required` 只是一条脱敏持久事实，不直接推给产品层；Runtime 生成绑定 workspace/conversation/actor 的完整 `approvalId/approvalKeys/arguments` 后，SSE 才发布一次权威 `approval:required`。Legacy 已发出的同 key 审批会被去重。同步 `/agents/chat` 与 SSE 都在 `succeeded|waiting_approval` 时提交会话消息，避免审批卡片因回滚丢失。

审批恢复会重新组装当前工作区 Profile，而不是以空 system prompt 重建 Native Agent；checkpoint binding 因而能在 Profile 未变化时继续，在 Skill/Profile 配置确实变化时 fail closed。真实 PostgreSQL 端点门禁使用确定性模型但保留实际 Handler、Postgres saver、事件表和独立数据库连接，覆盖 `/chat → /events → approval resume` 与 `/chat/stream → /events` 两条路径、审批消息提交、事件游标分页及随机测试 Schema 清理。

## 权限和恢复约束

- 必须由已认证宿主传入 workspace、conversation、actor。内部 thread_id 从三者及 Agent 名称生成；调用者不能传任意 LangGraph config/Command 读取另一范围。
- 工具集合必须与定义完全一致。宿主工具、子智能体入口和 middleware-owned tools 是三个互斥来源，名称冲突、未声明或未解析均拒绝；middleware 工具只有显式列入 `AgentDefinition.tools` 才能进入图，其 Schema 与描述进入 checkpoint binding。类型化 `input_model` 与平台动态工具的 `input_schema_override` 均受支持：后者以原始 JSON Schema 暴露给模型，同时用收紧为 `extra=forbid` 的运行模型注入 call ID 并二次验证。非对象 schema、开放 `additionalProperties` 或声明宿主保留字段时 fail closed。
- 输入 schema 不暴露注入的 call ID。身份与 session 来自请求局部 ContextVar，执行时覆盖为宿主值；模型不能指定。
- deny 优先；写工具使用现有 requires_confirmation 分类及 requires_approval 元数据。中断发生在实际工具入口、最终参数校验之后，批准绑定具体参数、调用 ID、thread 与配置指纹。
- 内部 resume 仅接受当前全部 interrupt ID 的 approve/reject 决策；公共 resume 额外绑定认证 thread 与当前全部 approval keys。审批之后 middleware 改写参数会导致指纹不匹配并拒绝执行。编辑、部分批准、自定义中断恢复尚未提供。
- checkpoint 中保存定义指纹；类型化 schema 或动态 JSON Schema override 的任何变化都会改变 binding，旧 checkpoint 因而拒绝恢复。工具实现、模型配置或 middleware 配置变化必须由宿主提升 revision。
- 基础模式在同进程相同 thread 上互斥；传入 PostgresAgentPersistence 后增加数据库 session advisory lock 和工具结果账本，并已验证真实进程竞争。基础模式串行访问宿主 AsyncSession；持久模式拒绝共享 session，平台式工具经 context.session_factory 获得每次调用独立的会话，成功调用提交、失败调用回滚，业务提交先于账本完成记录，真实崩溃窗口已验证。容量与网络分区治理尚未完成。
- 模型包装最内层执行预算校验；成功模型节点的计数进入图状态，审批恢复保留累计计数，外层重试不能在同次 invocation 绕过预算。模型失败后的尝试次数尚无独立持久账本，不代表全局成本精确记账。
- Workspace 入口为每次请求设置单调时钟 deadline；同一 `AbortSignal` 由主图、一级子图、模型与工具边界共享，子 Profile 不重新计时。图调用与信号竞速，到期时取消本地 invocation，写入脱敏 `deadline_ms` 起始元数据和 `reason=deadline_exceeded` 终态，并向公共协议投影为 `aborted`。
- 显式用户取消沿用同一传播通道，但保留原取消原因；先触发的原因不可被后续 deadline 覆盖。Python 任务取消不能撤销已经提交的外部副作用，工具幂等、跨进程租约与 fencing 仍需 B2 后续批次完成。

middleware 和工具实现是可信 Python 扩展，上述措施不是任意恶意 Python 的隔离沙箱。原生返回/历史包含状态，宿主仍需按平台要求脱敏和控制暴露。

## 验证与下一步

A2 阶段快照：联合回归 **111 passed in 25.43s**：105 项原链基线、2 项真实后端环境集成、4 项差分/原生门禁。当前累计口径见[长期进度](../../progress/AGENT_UPSTREAM_ALIGNMENT_PROGRESS.md)。门禁内部执行固定八项：旧 Runtime 五项一致、三项未支持；原生高码路径七项一致、一项 Deep Agents backend 未支持。十组原生边界检查涵盖跨范围/配置恢复拒绝、批准/拒绝、参数篡改、多审批、并发重复恢复、恢复预算、middleware 重试预算、运行中取消、工具 schema、模型失败后不重复已完成工具。全部使用确定性模型与内存 checkpointer。

后续 B1 已接入[真实 PostgreSQL 持久执行](POSTGRES_PERSISTENCE.md)，具备检查点、工具账本、进程互斥和核对记录；已验证客户端进程退出、工具提交窗口和审批竞争。Rank 2 已补齐 Native 动态工具 Schema、公共响应、公共审批恢复、一级子智能体、副作用审批传播、主 Agent deferred loading、声明式 middleware-owned tools、Plan-and-Execute 完成门禁、公共 API/SSE 适配、真实 PostgreSQL 端点组合门禁、前端事件游标续传及默认入口切换。生产灰度的真实流量观察与回滚演练仍须在部署环境完成。
