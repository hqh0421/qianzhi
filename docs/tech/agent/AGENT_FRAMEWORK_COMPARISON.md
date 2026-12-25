# 主流 Agent 框架架构对比与千智高码框架优化方向

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

版本：V1.1 草稿

更新时间：2026-08-23

状态：调研对比 + 优化建议；**调研结论与优化建议不构成已实现能力**，以[代码事实基线](../../CODE_SYNC_BASELINE.md)和 `docs/tech/` 当前实现文档为准。

关联文档：

- 千智当前总架构：[AGENT_ARCHITECTURE.md](AGENT_ARCHITECTURE.md)
- 千智 Agent 实现：[AGENT_TECH_IMPLEMENTATION.md](AGENT_TECH_IMPLEMENTATION.md)
- 千智 V2 高码与 Agent SDK 规划：[../prd/modules/09-agent-code-development.md](../../prd/modules/09-agent-code-development.md)
- 工具调用形态调研：[../reference/agent-tool-calling-landscape-2026.md](../../reference/agent-tool-calling-landscape-2026.md)

## 1. 结论摘要

2026-09-03 校正：三层规范与实施顺序统一到[三层架构](AGENT_THREE_LAYER_ARCHITECTURE.md)。LangChain 提供基础 Agent loop 和 middleware，LangGraph 提供持久执行机制，Deep Agents 组装默认能力。外部源码细节保留原调研版本快照，不承诺随上游自动更新。

千智的"高码框架"（`backend/app/core/agent/` 的 `AgentRuntime` + `SubAgentDefinition`/`SubAgentRegistry` + 六个领域子智能体 + 统一入口）在形态上属于 **OpenAI Agents SDK / LangChain AgentExecutor 同代**的多轮 function-calling 架构：

- 全局主 Agent 多步 ReAct tool-calling loop；工作流局部编排器复用同一 runtime；子智能体按复杂度
  自适应 ReAct / Plan-and-Execute
- 子智能体以 function tool 形式被主控委派（supervisor 模式）
- 请求级工具白名单与所有权隔离
- SSE 进度流 + 关系库快照持久化
- 渐进式工具发现（search_tools / load_tool_detail / upfront_tools）

与 2025-2026 主流框架对比，核心差距不在"能不能跑多步循环"，而在**执行模型与生产治理的抽象层**：

1. **无独立执行图/状态机抽象**：LangGraph 用 StateGraph + checkpointer 把"状态转移 + 持久化 + 恢复"变成一等公民；千智的循环是命令式 `for step in range(...)`，resume 靠全量消息快照，无时间旅行、无图级可视化。
2. **完整策略对象仍缺失**：子智能体已有确定性策略决策、独立规划调用、执行事件和一次重规划，
   主 `AgentRuntime` 已接入 Plan Runtime、步骤校验与检查点，但仍由命令式 runner 承载。
   与 Codex / Claude / LangGraph 的可插拔策略、状态机和持久 checkpoint 仍有差距。
3. **生命周期形态不同**：Codex / Claude Agent 是"长活会话 + 可接管命令式进程"（交互式、可中断可续跑）；千智是"每轮 HTTP 请求的短活循环 + 状态落库"，更接近 SaaS 平台形态。这不是差距而是形态选择，但说明主流治理能力（步骤级 checkpoint、human-in-the-loop 中断点、审计 replay）需要按平台形态自建。
4. **观测链路弱**：OpenAI Agents SDK 的 tracing、LangSmith、OpenTelemetry 都是"开箱即用"的 span 树；千智是自研轻量 span/事件流，无标准导出。
5. **运行时环境抽象缺位**：Codex/Claude 有 sandbox 或权限沙盒（文件/命令/网络最小权限）；千智当前是"请求级工具审批（risk_only 三模式）"，无独立的代码/命令执行沙箱。V2 已把受控代码扩展列入计划。

**优先优化方向（详见第 6 节）**：

- P0：把 V1 子智能体有界混合策略升级为可校验、可持久的 `AgentStrategy` 对象，
  并优先验证计划/工具步骤 checkpoint 的持久恢复；时间旅行后置，不作为三层基础改造门禁。
- P0：接入标准观测（OpenTelemetry / 自研 trace 树导出），让子智能体 span 与工具 span 形成可检索树。
- P1：给运行时补充 token 级滑窗压缩与工具结果摘要治理，替换"仅会话层 15 轮摘要 + loop 内预警"。
- P1：明确手写代码执行与命令执行的安全边界（沙箱或独立 runner，对齐 V2-D）。
- P2：多智能体协作从"单层委派"扩展为受控的层级拓扑（supervisor / 并行专才），但保持"子智能体默认不递归"的门禁。

---

## 2. 千智"高码框架"现状（代码事实）

本节为当前实现事实，证据来自 `backend/` 代码与[代码事实基线](../../CODE_SYNC_BASELINE.md)。更完整的模块职责与演进历史见 [AGENT_TECH_IMPLEMENTATION.md](AGENT_TECH_IMPLEMENTATION.md)。

### 2.1 总体拓扑

```mermaid
flowchart LR
  User["用户"] --> Entry["workspace_agent 统一入口"]
  Entry --> Router["代码优先保守路由器<br/>(关键词/领域/置信度)"]
  Router -->|"单领域只读快速路径"| Specialist["knowledge / research / file / data"]
  Router -->|"监督路径"| Runtime["AgentRuntime"]
  Runtime --> Planner["全局主 Agent LLM loop"]
  Planner -->|"function tool 委派"| Sub["workflow / knowledge / research / file / data / skill 子智能体"]
  Planner -->|"search_tools / load_tool_detail"| Discovery["动态工具发现与渐进注入"]
  Sub --> SubLoop["子智能体独立 LLM loop"]
  Runtime --> State["AgentRuntimeState 落库 / resume"]
  Runtime --> SSE["SSE 进度事件流"]
```

### 2.2 执行循环

- `AgentRuntime.run()`（`core/agent/runtime.py:646`）是命令式 `for step in range(start_step, effective_max_steps)` 循环（:946）：模型调用 → 解析 tool_calls → 执行工具 → 结果作为 tool message 回灌 → 下一轮。
- 终止条件：模型返回空 tool_calls（:1655）、步数耗尽、abort 信号（:948-950）。
- 主 `AgentRuntime.execution_mode` 支持 `react / plan_and_execute / function_calling / single_turn`；其中主运行时的
  `plan_and_execute` 已由程序持有计划状态、步骤执行与验收。子智能体另有 `executionStrategy`，`auto` 通过确定性
  评分选择 ReAct 或独立“规划调用 → 执行循环”，并保留一次重规划硬上限。
- 错误分层：模型调用异常 → `fatal_errors` 终止；工具失败 → 结构化 Observation 进 `all_errors`，不影响终态（:826-828）；连续 ≥3 轮全失败注入恢复提示（:1640-1654）。

### 2.3 子智能体体系

- `SubAgentDefinition` 包含 `name / description / system_prompt / tools / upfront_tools / max_steps /
  max_parallel_tools / execution_strategy`；七个内置 Agent 运行时默认 `auto`。
- `run_subagent()`（:158）有独立 LLM loop 和独立工具集（= 发现工具 + upfront 完整 schema，:990）。
- 子智能体通过主控的 function tool 委派（`SubAgentInput{task, maxSteps, executionStrategy}`）；主控可显式
  覆盖自动策略。结果回灌包含 `executionReport`，保留策略、计划和重规划元数据。
- **默认不能递归**：子智能体 tools 只含内部工具，不再注入子智能体 schema（V1 不变量之一）。
- 步数耗尽未完成时基于结构化执行报告生成精确续传提示，主控可重新委派（`_build_main_agent_continuation_hint`，:227-295）。

### 2.4 路由与工具治理

- 代码优先路由器（`services/workspace_agent/routing_service.py:70`）：关键词/正则匹配单领域只读意图 → 快速路径（knowledge/research/file/data，带置信度）；多领域、写操作、有历史、有附件/资源 → 监督路径。
- 全局主 Agent 默认只暴露九个入口：七个子智能体委派工具 + `search_tools` + `load_tool_detail`（总架构第 2 节）。
- 工具所有权隔离：子智能体只拿到 `definition.tools` 过滤的 registry；主控 allowlist 显式剔除子智能体内部工具（runtime.py:752、:766）；discovery 不能重新加载已归属子智能体的内部工具。
- 渐进式注入：`upfront_tools` 直注高频 schema，其余经 `search_tools`/`load_tool_detail` 摘要搜索 + 详情加载（`subagent_tooling.py`）；`load_tool_detail` 在循环内动态注入 `openai_tools`（runtime.py:1488-1502）。

### 2.5 生命周期

- abort：`AbortSignal` + `AbortManager` 全局注册表，两阶段取消（`abort.py:132-172`）；模型调用可中断（`_abortable_chat`，:2111-2145）。
- resume/checkpoint：`agent_runtime_state_service.py` 全量保存 `messages / current_step / tool_results / extra`；审批恢复走 `waiting_approval` 状态 + 30 分钟过期 + 行锁（runtime.py:687-714），重放 `pendingToolCalls` 不重调模型。恢复粒度是"步"，无逐 token checkpoint。
- 审批：`tool_safety.py` 三模式 `risk_only / ask_every_time / full_access`，写操作工具（工作流/邮件/日历/IM）固定确认；`approval_key = sha256(工具名+参数)`。

### 2.6 上下文、观测与持久化

- 上下文压缩在**会话层**：`context_compression_service.py` 阈值 15 轮、LLM 摘要、历史上限 20 条；loop 内只做 token 预算估算/告警，无滑窗截断。
- trace：子智能体 span（`subagent_*` 事件）+ 工具 trace（携带 `quality`/`budget`）+ `workflow_trace_service.py` 嵌套子 span 展开；自研，无 OpenTelemetry 集成。
- SSE 事件类型：`route:decided/escalated`、`step:started/updated/completed`、`subagent:*`、`approval:required`、`chunk`、`heartbeat`、`aborted`、`done`、`error`（`api/v1/agent.py:526-913`）。
- 持久化：会话/消息关系库落库；运行状态 `AgentRuntimeState` 全量快照（保留 3 个/清理旧状态）。

### 2.7 预算与步数控制

- 每工具调用预算 `TOOL_CALL_BUDGETS`（web_search 15、web_fetch 3、browser 2 等）+ 同参数缓存复用（runtime.py:57-65、:1358-1372）；子智能体另有 `SUBAGENT_TOOL_CALL_LIMITS`（subagent.py:60-70）。
- 步数预算（5/10/12/上限20）：`resolve_workspace_agent_max_steps`（`workspace_agent/step_budget.py:55-84`）基于关键词启发式意图分级。
- 最终综合回答保护：末步仍有 tool_calls 时强制 `_synthesize_final_answer`（最多 2 次尝试，runtime.py:1661-1684、:2185-2192）。

---

## 3. 主流框架架构调研

> 调研说明：本环节外部实时核对的网络通道不可用（WebSearch/WebFetch 被网络策略拦截），
> 本节基于**本地已有调研记录**（[工具调用形态调研](../../reference/agent-tool-calling-landscape-2026.md)、
> [AI Agent 生成架构调研](AI_AGENT_GENERATION_ARCHITECTURE.md)、
> [AGENT_TECH_IMPLEMENTATION.md](AGENT_TECH_IMPLEMENTATION.md) 中的 Sim/Codex/OpenAI Agents SDK/LangGraph 对齐记录）
> 加**公开且相对稳定的架构事实**整理。各框架仍在快速演进，落地前应以对应官方文档最新版核对，
> 官方链接见第 8 节。本节不构成对任何框架最新版本的精确承诺。

### 3.1 OpenAI Codex（Codex CLI / Codex Cloud）

架构核心：**模型无关的本地 Agent 运行时（Rust）+ 沙箱 + 审批 + 会话 JSONL 记录**。

源码事实（`reference-projects/openai_codex`，2026-08 快照）：

- 运行时：`codex-rs/core` 是业务逻辑（agent loop、prompt、审批、执行），被 TUI/桌面 app/IDE 多种 UI 复用（`core/README.md`）；`codex-rs/tools` 负责工具装配与适配（`ToolSpec/ConfiguredToolSpec/ToolExecutor/ToolCall/ToolOutput`），MCP 工具与本地工具统一转成 Responses API 形状。
- 工具调度：`tools/` 下分 `registry.rs`（ToolRegistry）、`router.rs`（工具路由）、`parallel.rs`（并行）、`orchestrator.rs`（编排）、`approvals.rs`、`sandboxing.rs`；`core/src` 另有 `exec.rs` / `exec_policy.rs`（命令执行与策略）、`apply_patch.rs`（编辑）、`shell-command` crate。
- **审批模型**：`ApprovalAction` 是详尽的按操作类型事件枚举——`Shell`、`ExecCommand`、`Execve`、`ApplyPatch`（含文件级 diff）、`McpToolCall`、`Network` 等（`tools/approvals.rs:66`）。审批粒度到"命令/文件/网络"，比"工具名+参数哈希"更细。
- **沙箱**：macOS Seatbelt（`/usr/bin/sandbox-exec`）、Linux bubblewrap（`bwrap`，含 user namespace 检测与降级）、Windows restricted-token backend；由 `SandboxPolicy` 模型（read-only / workspace-write / split filesystem policies）统一描述读写根与 carveout（`core/README.md`）。
- 上下文管理：`compact.rs` / `compact_token_budget.rs`（迭代压缩 + token 预算）、`context/` + `context_manager/`。
- 子代理/协作：`agents_md.rs`（解析 AGENTS.md）、`codex_delegate.rs`（委派）、`skills/` crate（`interface/invocation/loading/selection/model_delegation`）。
- 会话形态：交互式长活进程，可打断、可"接管（take control）"、可 `--resume`；会话 JSONL 全量记录（replay/审计）。

### 3.2 Anthropic Claude Code / Claude Agent SDK

架构核心：**交互式长活进程 + 配置文件/权限/hooks 分层治理 + 本地文件系统工具**；SDK 把整条能力封装成可编程 API。

- 运行时：Claude 原生 tool-use loop；内置工具（Bash、Read、Write、Edit、Glob、Grep、Todo、WebSearch、WebFetch 等）+ MCP 工具 + Skills + Subagents。
- Skills：markdown 指令 + 资源文件（`.claude/skills/`），frontmatter 声明用途，按需/条件加载——"能力说明"与"真实工具"分离。
- Subagents：`.claude/agents/*.md`（name/description/tools/model），作为独立上下文隔离的 agent 被主 agent 经 Task 工具调用。
- 治理：settings 分层（组织/项目/用户）+ permissions（allow/deny/ask，按工具+参数模式匹配）+ hooks（PreToolUse/PostToolUse/UserPromptSubmit/Stop）实现自动化与门禁；sandbox 可配置受控执行。
- 会话：`--resume / --continue / --fork`、会话 JSONL 持久化、checkpoint（git 快照）。
- SDK（claude-agent-sdk，TS/Python）：`query()` 返回异步消息流（`result`/`stream_event` 等），`options` 支持 tools / permissions / hooks / mcpServers / sandbox / sessionStore。
  - **会话持久化为可插拔契约**：官方提供 `SessionStore` 参考适配器（S3 / Redis / Postgres，`examples/session-stores`），统一 `append()/load()/delete()` 接口 + 13 项行为契约 conformance 套件，`resume: 'session-id'` 直接续跑；主进程不删除 store 数据，保留策略由应用负责。
- Claude 平台侧另有 Managed Agents、Tool Runner（无状态 agent 循环）、Code Execution（沙箱代码执行）、Context Management（托管上下文压缩）等服务端能力。

### 3.3 OpenAI Agents SDK（openai-agents-python / openai-agents-js）

架构核心：**"Agent 是纯配置对象、Runner 是执行器"的极简分离；handoff 作为一等公民；tracing 内建**。

源码事实（`reference-projects/openai_openai-agents-python`，2026-08 快照）：

- Agent 原语（`src/agents/agent.py`）：`Agent` 是 `@dataclass`——`name / instructions / prompt / handoffs / model / model_settings / input_guardrails / output_guardrails / output_type / hooks / tool_use_behavior`；`AgentBase` 持有 `tools / mcp_servers / mcp_config`，`get_all_tools()` 合并 MCP 与本地工具。
- 执行模型（`src/agents/run.py` + `run_internal/`）：`Runner.run()` 是 `while True` 的 **turn 状态机**——模型调用 → 按 `NextStep*` 分派：`FinalOutput`（跑 output guardrails 收尾）、`Interruption`（approval 中断）、`Handoff`（换 `current_agent` 继续）、`RunAgain`（持久化 turn 后继续）。
- 多 Agent：**handoffs 对模型就是特殊工具**（`resolve_tool_name_collisions` 把 handoffs 与 tools 一并去重）；`agent-as-tool` 是包装成 FunctionTool、内部嵌套 `Runner.run()`（官方区分："handoffs 把对话历史交给新 agent，agent-as-tool 则作为工具被调用"）；并行 guardrails 用 `asyncio.gather`。
- 会话/持久化：`Session` Protocol（`get_items/add_items/pop_item/clear_session`）有 sqlite/redis/mongo/dapr/sqlalchemy 等实现 + 服务端 Responses 会话；**`RunState` JSON 快照**（schema 版本化）是 "durable pause/resume boundary"，支持 `approve/reject/add_input/get_interruptions`——即 HITL 的可序列化中断点。
- Lifecycle hooks（`src/agents/lifecycle.py`）：`RunHooksBase` / `AgentHooksBase`——`on_llm_start/end`、`on_agent_start/end`、`on_handoff`、`on_tool_start/end`。
- Tracing（`src/agents/tracing/`）：`Trace/Span` + 类型化 span 数据（Agent/Turn/Function/Generation/Handoff/Guardrail）+ 可插拔 exporter（Console / OpenAI 后端 ingest）。
- 官方推荐范式：极简 + 可组合（替代 Swarm）。

### 3.4 LangGraph

架构核心：**把 Agent 执行建模成状态机/图——状态、持久化、恢复、HITL、时间旅行都是图的一等能力；"graph 是执行模型，不是提示词"**。

源码事实（`reference-projects/langchain-ai_langgraph`，2026-08 快照）：

- StateGraph（`langgraph/graph/state.py`）：`add_node / add_edge / add_conditional_edges / set_entry_point / compile`；状态由 Channels 建模（`BaseChannel`、`LastValue`、`BinaryOperatorAggregate`、`DeltaChannel`、`NamedBarrierValue`），reducer 用 `Annotated[Type, reducer]`。
- Checkpointer（`langgraph/checkpoint/`）：`Checkpoint` TypedDict（`v/id/ts/channel_values/channel_versions/versions_seen`）+ `BaseCheckpointSaver`（`get_tuple/list/put/aget_tuple/...`），以 `thread_id` 为键；后端独立成 `checkpoint-sqlite` / `checkpoint-postgres`。
- 时间旅行（`pregel/main.py`）：`get_state / get_state_history / update_state`——可回滚、分叉、编辑历史状态。
- Human-in-the-loop：`interrupt(value)` / `Command`（`langgraph/types.py:799/851`）在节点内暂停等待外部输入恢复。
- 流式：`Pregel.stream / astream` + `stream_events / astream_events`。
- 多 Agent：prebuilt 目录当前导出 **`create_react_agent`**（`ToolNode`、`interrupt.py`、`tool_validator.py`）；`create_supervisor` / Swarm 不在主仓库（独立于 `langgraph-supervisor` 等包）。
- 执行引擎：`pregel/`（`_algo/_executor/_runner/_loop/_io`）是并行图执行器；长期记忆 `Store`（`langgraph/store/`）跨会话共享。
- LangSmith 提供观测/eval；LangGraph Platform 提供部署（Threads、checkpointer、调度）。

### 3.5 DeepAgents（langchain-ai/deepagents）

架构核心：**在 LangGraph 之上提供 opinionated harness——middleware 可插拔地改写"模型调用前/后、工具执行前后、状态准备"各阶段；filesystem、subagents、skills、memory、context 管理开箱即用**。

源码事实（`reference-projects/langchain-ai_deepagents`，2026-08 快照）：

- 三层关系（`libs/ARCHITECTURE.md`）：LangGraph = 运行时（state/checkpoints/streaming/interrupts）；LangChain `create_agent()` = 最小 agent 抽象（model + tools + middleware → loop）；**Deep Agents = 在 `create_agent()` 之上组装默认 middleware 栈与 backends**，不引入新运行时。
- **Middleware 是核心机制**：`deepagents/middleware/` 下有 `filesystem`（文件权限）、`permissions`、`subagents`、`async_subagents`、`summarization`（历史摘要）、`_message_eviction` / `_overflow_clip`（上下文管理）、`skills`、`memory`、`_prompt_caching`、`_tool_exclusion`、`patch_tool_calls`（改写工具调用）、`rubric`、`_fs_interrupt`（基于权限的 HITL）；另有 LangChain 的 `HumanInTheLoopMiddleware` / `InterruptOnConfig`。
- 关键设计：**工具可见性 ≠ 权限执行**（模型能看到工具，调用仍可被权限拒绝/中断）；`DeepAgentState` 的 messages 用 `DeltaChannel` reducer 让 checkpoint 在长线程中线性增长。
- Backends（`backends/`）：`filesystem / sandbox / local_shell / state / store / composite / context_hub / langsmith`——文件、记忆、shell 执行、状态持久化都走可替换后端。
- 现代形态：仓库含 `deepagents`（核心 harness）、`deepagents_code`（终端编码 agent，类 Claude Code）、`deepagents_acp`（Agent Client Protocol）、`deepagents_cli`；官方定位 "batteries-included agent harness"、"Inspired by Claude Code"，安全采用 "trust the LLM" 模型（边界在 tool/sandbox 层）。
- 子 Agent 采用隔离上下文；观测/eval 走 LangSmith。

### 3.6 LangChain

架构核心：**"组件生态 + 统一抽象接口"**（Runnable / LCEL / 工具适配 / 大量第三方集成）；运行时职责已移交给 LangGraph。

源码事实（`reference-projects/langchain-ai_langchain`，2026-08 sparse 快照）：

- `langchain-core`（`libs/core/langchain_core/`）：`runnables/`（base / config / retry / fallbacks / branch / router / passthrough——即 LCEL 管道原语）、`tools/`（base / structured / convert——BaseTool 与工具适配）。
- **legacy AgentExecutor 已迁出主包**：`libs/langchain/langchain_classic/agents/` 下保留 `AgentExecutor`（agent.py）、`mrkl`、`react`、`tool_calling_agent`、`openai_functions_*` 等旧实现；主包不再承载 agent 运行时。
- 分工现状：LangChain create_agent 提供基础 Agent loop 和 middleware；LangGraph 承担状态与持久执行，Deep Agents 在 LangChain 之上组装能力。create_agent 属于 LangChain，Deep Agents 不建立第二个执行引擎。

### 3.7 一页对比表

| 维度 | OpenAI Codex | Claude Code / Agent SDK | OpenAI Agents SDK | LangGraph | DeepAgents | 千智当前 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 运行形态 | 本地/云 CLI 长活进程 | 本地/云 CLI 长活进程 | SDK（库）+ SaaS | SDK + Platform | SDK + LangSmith | HTTP + SSE 短活循环（SaaS） |
| 执行模型 | Rust agent loop | 模型 tool loop | Runner loop | **状态机/图** | LangGraph 图 + Agent 封装 | 命令式 for-step ReAct loop |
| 状态持久化 | 会话 JSONL | 会话 JSONL + git checkpoint | Threads/Runs | **Checkpointer（一等能力）** | 继承 LangGraph | 关系库全量快照 |
| 恢复/时间旅行 | resume + 可回滚 diff | resume/fork + checkpoint | 会话续跑 | **time travel / interrupt / HITL** | 继承 LangGraph | resume（步级，无时间旅行） |
| 多 Agent 协作 | 子 task / 委派（codex_delegate） | subagents（Task 工具） | **handoff / agent-as-tool / 并行** | create_react_agent（supervisor/swarm 在独立包） | **middleware 子智能体委派（隔离上下文）** | 单层委派（agent-as-tool） |
| 工具治理 | approval 模式 + allow-list | permissions + hooks + sandbox | guardrails + config | 自定义 | 工具 hooks | 请求级审批三模式 + 白名单 |
| 上下文管理 | 迭代压缩 | 托管/本地压缩 | session 管理 | reducer + 外部压缩 | LLMContext | 会话层 15 轮摘要 + 预算预警 |
| 观测 | JSONL + replay UI | 会话记录 | **内建 tracing + exporter** | LangSmith | LangSmith | 自研轻量 span/SSE，无标准导出 |
| 运行时环境 | **沙箱（本地/云）** | sandbox + 文件系统工具 | 无（宿主提供） | 无（宿主提供） | 无（宿主提供） | 无独立执行沙箱（仅审批） |
| 核心抽象 | 会话 + 审批 + 沙箱 | 配置/权限/hooks | Agent 对象 + Runner | **StateGraph + Checkpointer** | Profile + handoff | SubAgentDefinition + 白名单 |

---

## 4. 千智 vs 主流框架：架构差异

### 4.1 执行模型抽象

| 差异点 | 主流框架 | 千智当前 | 影响 |
| :--- | :--- | :--- | :--- |
| 循环实现 | LangGraph 是显式状态机（StateGraph + reducer + checkpointer）；OpenAI/Codex/Claude 是模型 tool loop | 主循环仍是命令式 `for step`，主子智能体均已有 Plan Runtime | 已有计划步骤 checkpoint；无通用图级可视化或时间旅行 |
| 策略对象 | OpenAI Agent 是纯配置对象；DeepAgents 有 Agent 基类；Codex 有配置层 | `SubAgentDefinition.execution_strategy` + 确定性 decision 已落地，但尚非统一可插拔状态机 | V2 继续升级为正式 `AgentStrategy` |
| 终止条件 | 模型自停 + 步数/预算 | 模型自停 + 步数 + 预算 + 连续失败恢复 | 接近；千智多了"连续失败≥3 次注入恢复"这一安全网 |

### 4.2 状态与恢复

| 差异点 | 主流框架 | 千智当前 | 影响 |
| :--- | :--- | :--- | :--- |
| 状态模型 | LangGraph：图节点间 checkpoint，节点粒度；Codex/Claude：会话 JSONL + git snapshot | 关系库全量快照（messages + step + extra） | 快照粒度是"步"；无 diff、无时间旅行、无法按节点回滚 |
| 审批恢复 | Claude Code 用 git checkpoint 回滚；LangGraph 用 interrupt 恢复 | `waiting_approval` 状态 + 30 分钟过期 + 重放 pendingToolCalls | 功能等价但不可回滚到"工具执行前"的任意状态 |
| 并发控制 | 会话/线程级 | 幂等缓存 + `ConversationLockContext` 防并发 | 已有基础，粒度较粗 |

### 4.3 多智能体协作

| 差异点 | 主流框架 | 千智当前 | 影响 |
| :--- | :--- | :--- | :--- |
| 协作原语 | OpenAI：handoff / agent-as-tool / 并行；LangGraph：supervisor / teams / swarm；DeepAgents：handoff 函数 | 仅 agent-as-tool（单层委派） | 无控制权移交、无对等并行专才；V1 刻意禁止递归 |
| 子智能体上下文 | 主流默认隔离上下文、只回传结果 | 已隔离：子智能体独立 loop、独立工具集 | 一致 |
| 委派门禁 | 主流靠 prompt + 运行时约束 | 工具所有权隔离 + discovery 边界（V1 不变量） | 千智的确定性更强，但扩展层级拓扑需走架构变更 |

### 4.4 生命周期与运行时环境

| 差异点 | 主流框架 | 千智当前 | 影响 |
| :--- | :--- | :--- | :--- |
| 形态 | Codex/Claude 长活交互式进程；SaaS 平台则是"每请求循环" | HTTP + SSE 短活循环（SaaS 形态） | 形态选择不同；需自建主流对应的治理能力 |
| 执行沙箱 | Codex 有本地/云沙箱；Claude Code 有 sandbox + 文件系统工具 | 无独立代码/命令执行沙箱，仅请求级工具审批 | 代码/命令执行的安全边界未闭环（V2-D 规划中） |
| 运行时部署 | 千智是 in-process 执行 + `skill_runner` 独立运行时（仅 skill） | 自建 | 无主服务外通用 runner |

### 4.5 治理与观测

| 差异点 | 主流框架 | 千智当前 | 影响 |
| :--- | :--- | :--- | :--- |
| 权限 | Codex approval policy；Claude permissions + hooks；OpenAI guardrails | 三模式审批（risk_only/ask_every_time/full_access）+ 白名单 + 所有权隔离 | 覆盖写操作确认；缺"工具执行前后 hook"式可编程门禁 |
| 观测 | OpenAI Agents SDK 内建 tracing；LangGraph 接 LangSmith；Codex JSONL + replay | 自研轻量 span + SSE 事件流 + workflow trace 嵌套展开 | 无标准导出（OTLP）、无可检索 trace 树、无 replay |
| 上下文压缩 | Claude 托管压缩；Codex 迭代压缩；LangGraph reducer + 外部压缩 | 会话层 15 轮摘要 + loop 内预算预警 | 无 token 级滑窗；长任务中途上下文不可控 |

### 4.6 与主流"核心抽象"的映射

| 主流抽象 | 千智对应 | 差距 |
| :--- | :--- | :--- |
| Agent 对象（OpenAI） | `SubAgentDefinition` | 已含执行策略配置；仍缺独立、可序列化的正式 `AgentDefinition` 协议 |
| Runner / Executor | `AgentRuntime` / `run_subagent` | 命令式循环 vs 状态图；无统一 `AgentExecutionContext`/`AgentResult`（V2 规划中） |
| Checkpointer | `agent_runtime_state_service` | 全量快照 vs 图节点级 checkpoint + 时间旅行 |
| Handoff | 单层 agent-as-tool 委派 | 无控制权移交原语 |
| Hooks | `progress_callback` / 审批 | 无工具前后 hook、无 session 级事件订阅 |
| Tracing | 自研 span/事件 | 无标准 exporter、无独立 trace 服务 |

---

## 5. 差距的本质

千智不是"没有多智能体"，也不是"循环跑不起来"。差距的本质有三层：

1. **完整抽象仍缺失**：V1 已把子智能体策略选择、计划和重规划做成独立模块与结构化事件，但主流框架
   会进一步把状态转移、持久恢复和观测做成可编程、可替换对象。千智已有计划步骤状态和恢复，跨实例持久性、通用回滚与时间旅行仍需独立验收。
2. **运行时与业务耦合**：千智把工具所有权、审批、路由、步数预算全部绑在 `workspace_agent` 链路上，通用内核与业务策略的边界靠文档约定维护（V1 基线的八入口、不变量）。主流框架用配置/策略对象天然解耦。
3. **生产治理未闭环**：步骤级 checkpoint、human-in-the-loop 断点、可检索 trace、标准观测导出、代码执行沙箱——这些是主流框架"企业级"标签背后的真实能力，千智或没有、或只到首版。这与 [AGENT_TECH_IMPLEMENTATION.md](AGENT_TECH_IMPLEMENTATION.md) 第 4 节的结论一致：下一步重点不是堆工具，而是 trace、lifecycle、资源上下文与外部集成治理。

需要说明：Codex / Claude Code 的"长活交互式进程"形态与千智的"SaaS 每请求循环"形态不同，前者不是千智必须照搬的目标；要学的是它们把治理能力（审批、沙箱、会话恢复、观测）做成**可组合层**的方式。

---

## 6. 优化方向与优先级

> 本节为**建议**，不构成已实现承诺。落地需按 V1 架构变更流程（固定评测集 + 评审）与 V2 PRD 对齐。

### P0（建议优先做，与 V2-A 对齐）

1. **执行策略插件化（AgentStrategy）**：在 V1 `auto / react / plan_and_execute` 有界混合执行基础上，
   复用已有 Plan Runtime，统一行为策略与执行机制边界；生命周期与高码入口已进入三层基础实现，完整策略插件协议按场景扩展。
2. **持久恢复优先，时间旅行后置**：先验证工具轮次、审批和计划检查点恢复，补齐事务提交、幂等与跨实例租约；快照 diff/分支调试按需求后续实现。状态回退不会撤销外部工具副作用，不能代替业务补偿。
3. **观测标准化**：把自研 span/事件映射到统一 trace 模型（可导出 OTLP 或提供可检索 trace API），子智能体 span + 工具 span + 引用形成完整树。OpenAI Agents SDK tracing / LangSmith 为参照。

### P1（生产化补齐）

4. **工具执行 hook 化**：在 `AgentToolRegistry.execute` 前后加可插拔的 pre/post hooks（审计、PII、成本、门禁），替代散落各处的审批判断。
5. **token 级上下文管理**：在会话层 15 轮摘要之外，增加 loop 内 token 滑窗截断或压缩，长任务中途上下文可控。
6. **统一 tool budget policy**：把 `TOOL_CALL_BUDGETS` / `SUBAGENT_TOOL_CALL_LIMITS` / 步数预算收敛为运行时统一预算策略对象（当前散在多个模块）。
7. **代码/命令执行沙箱边界**：V2-D 的受控代码扩展应尽早定义安全边界（独立 runner 或沙箱），避免后续把"模型生成的代码"直接暴露给宿主进程。

### P2（按真实需求）

8. **受控层级多智能体拓扑**：在不破坏 V1"子智能体默认不递归"门禁的前提下，为特定场景提供受控的 supervisor / 并行专才拓扑。
9. **handoff 原语（可选）**：评估是否引入"控制权移交"式协作（DeepAgents / LangGraph swarm 风格），作为 agent-as-tool 的补充。
10. **Agent Package / SDK 化**：承接 V2 的 Agent Definition、AgentExecutionContext、AgentResult、AgentEvent、SDK/CLI 与版本治理。

### 不建议做的

- 上游复用选型进入长期对齐专项：比较 LangGraph/Deep Agents 适配与继续自研的行为差异和维护成本；保留 V1 权限与工具所有权回归，不预先排除接入上游运行依赖。
- 不照搬 Codex/Claude 的 CLI 长活进程形态——千智是 SaaS 平台，短活循环 + 状态落库是正确的形态选择。
- 不给子智能体开放默认递归——V1 明确禁止，评测证明收益前维持。

---

## 7. 与 V2 高码规划的关系

本对比文档的优化方向与 [V2 Agent SDK、Harness 与高码开发规划](../../prd/modules/09-agent-code-development.md) 直接衔接：

- V2 的 `AgentStrategy`（react / plan_and_execute / evaluator_optimizer / deterministic_workflow）正是本文档 P0-1"执行策略对象化"的产品化落地。
- V2 的 `AgentDefinition / AgentExecutionContext / AgentResult / AgentEvent` 对应本文档 P0-2/P0-3 的状态与观测抽象。
- V2 的"受控代码扩展与沙箱"对应本文档 P1-7。
- V2 明确"不承诺多级无限递归子智能体"，与本文档 P2-8 的受控拓扑一致。

因此本对比文档的 P0/P1 建议应进入 V2-A / V2-B 的排期评估，而不是另起炉灶。

---

## 8. 参考来源

> 外部调研基于本地克隆源码快照 + 本地已有调研记录；网络实时核对通道受限时以仓库 README/文档为准。各框架版本以克隆时（2026-08-17）默认分支为准，落地前请以官方最新文档核对。

### 本地源码快照（调研用，非运行依赖）

- `openai/codex`（Codex CLI / AgentCore，Rust）
- `anthropics/claude-agent-sdk`（Claude Agent SDK，TS + Python）
- `openai/openai-agents-python`（OpenAI Agents SDK）
- `langchain-ai/langgraph`（LangGraph Python + JS）
- `langchain-ai/deepagents`（DeepAgents）
- `langchain-ai/langchain`（LangChain core，sparse 检出）

### 官方文档（建议核对最新版）

- OpenAI Codex: https://github.com/openai/codex
- Claude Agent SDK: https://github.com/anthropics/claude-agent-sdk ；Claude Code 文档 https://code.claude.com/docs
- OpenAI Agents SDK: https://openai.github.io/openai-agents-python/
- LangGraph: https://langchain-ai.github.io/langgraph/
- DeepAgents: https://github.com/langchain-ai/deepagents
- LangChain: https://docs.langchain.com/

### 千智内部参考

- [AGENT_TECH_IMPLEMENTATION.md](AGENT_TECH_IMPLEMENTATION.md)（AgentRuntime、子智能体、与 Sim/OpenAI/LangGraph 对齐记录）
- [AGENT_ARCHITECTURE.md](AGENT_ARCHITECTURE.md)（当前规范性总架构，内部保留版本记录）
- [../reference/agent-tool-calling-landscape-2026.md](../../reference/agent-tool-calling-landscape-2026.md)（CLI+skill 与 MCP 分层）
- [AI_AGENT_GENERATION_ARCHITECTURE.md](AI_AGENT_GENERATION_ARCHITECTURE.md)（Copilot Studio / OpenAI / Agentforce / LangChain / Anthropic 调研）
- [../prd/modules/09-agent-code-development.md](../../prd/modules/09-agent-code-development.md)（V2 高码与 Agent SDK 规划）
