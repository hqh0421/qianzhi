# Agent Runtime：Legacy 退役评估与迁移计划

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档版本 v2.0｜适用版本：历史 V2（V3 待专项复核）｜状态：评估完成，未开始迁移｜更新时间：2026-11-11｜上级入口：[V2 产品规划](../prd/modules/README.md)

## 1. 结论先说

**不能"把 legacy 删掉"了事**。`subagent.py` 是一个混合文件，里面同时住着 Framework 层的定义契约和 Legacy 的执行循环。删文件会连带删掉 15+ 处仍在引用的定义类型。

正确切法是把它拆成三类，只退役第三类：

| 类别 | 内容 | 归属 | 处置 |
| :--- | :--- | :--- | :--- |
| **A 定义层** | `SubAgentDefinition`、`SubAgentRegistry`、`SubAgentResult` | Framework | **保留**，被 15+ 处引用，是两条链路共用的唯一事实源 |
| **B 单次模型调用** | `_call_subagent_model` | 应是 model 层，不是 agent 运行时 | **迁走**，迁完 acceptance / judge 即解耦 |
| **C agent 循环** | `run_subagent`、`AgentRuntime` | Runtime（Legacy） | **退役**，按调用点逐个迁到 Native |

## 2. 调用点清单（实查，非推断）

### 2.1 C 类：`run_subagent` 共 6 处

| # | 位置 | 场景 | 迁移难度 | 说明 |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `core/agent/runtime.py:1681,1733` | Legacy 主循环内部自用 | — | 随 `AgentRuntime` 一起退役，无需单独迁 |
| 2 | `core/nodes/handlers/_agent.py:55` | **工作流里的 agent 节点** | 中 | 生产链路。需要把工作流节点上下文（step_outputs / variables / 审批已授予标记）映射到 Native 上下文 |
| 3 | `services/workspace_agent/runtime_service.py:120` | 工作台对话的 legacy 分支 | 低 | 已有 Native 分支（`settings.agent_runtime_backend == "native"`），删分支即可 |
| 4 | `services/workspace_agent_run_service.py:91` | 无会话的 agent 单跑 | 中 | 需 Native 的"单次 agent 运行"入口 |
| 5 | ~~`services/harness_experiment_executor.py:102`~~ | **RSI 实验执行器** | ~~中~~ | **已完成（2026-11-11）**：改走 Native，实验与生产共用同一执行内核，用进程内快照满足 FR-7 不落库。新增 AST 守卫禁止再引用 `run_subagent`；8 项离线测试。真实模型端到端仍未跑 |

### 2.2 B 类：`_call_subagent_model` 共 3 处（不含定义处）

| # | 位置 | 用途 | 迁移难度 |
| :--- | :--- | :--- | :--- |
| 1 | `core/agent/acceptance.py:79` | 验收判定（调一次模型拿结论） | 低 |
| 2 | `services/harness_judge_service.py:143` | RSI 盲评 judge | 低 |
| 3 | `subagent.py:456,1525` | Legacy 内部自用 | 随 C 类退役 |

这两处只需要"调一次模型、拿到文本"，不需要完整的 agent 循环。**它们挂在 `subagent` 模块下纯属历史原因**，属于最该先解耦的部分。

### 2.3 门面层的不一致（额外发现）

`HarnessAgent`（`harness/create_agent.py`）是 Harness 对外的 SDK 门面，但它的 `run()` 调用的是 **Legacy 的 `AgentRuntime`**，不是 `GraphRuntime`。目前只被 `harness/scenarios/runner.py`（评测场景）使用。

这意味着当前实际有三条执行路径：

| 路径 | 实现 | 使用者 |
| :--- | :--- | :--- |
| Legacy 循环 | `runtime.py` 的 `AgentRuntime` | `HarnessAgent` 门面、工作流 agent 节点、工作区独立运行 |
| Native 图 | `graph_runtime.py` 的 `GraphRuntime` | 工作台对话（生产默认） |
| 子代理直调 | `subagent.run_subagent` | 上述 Legacy 路径内部 |

门面叫 Harness 却落在 Legacy 上，是收敛时最该先理顺的一处——**否则"删掉 legacy"会先把自己的 SDK 门面打掉**。

## 3. 不退役的代价

不是"留着也没事"：

1. **RSI 结论可能失效**。生产走 Native、实验走 Legacy，实验测出"候选比基线好"是在一个生产已不用的引擎里测的。这是模块 16 的根基问题。
2. **语义漂移**。Legacy 有 `forcedContinuations`、`needsContinuation`、`plan_and_execute`；Native 此前只有硬护栏。同一份子代理定义在两边行为不同，出问题时无法用一份文档解释。
3. **预算口径不同**。Legacy 按子代理各自的 `max_steps` 硬截断；Native 现在按任务类别分档。两套数字会让面板与报告对不上。
4. **测试面翻倍**。每改一次子代理行为要验两遍。

## 4. 迁移顺序（按风险从低到高）

**Phase 1 — 解耦 B 类（低风险，先行）**
把 `_call_subagent_model` 抽成 model 层的单次调用（形如 `app/core/model/single_call.py`），`acceptance.py` 与 `harness_judge_service.py` 改引用。
完成标志：这两处不再 import `app.core.agent.subagent`。

> **已完成（2026-11-12）**：实现上移 `app/core/model/single_call.py::call_model_once`；`acceptance.py` 与 `harness_judge_service.py` 已不再从 subagent 引入 B 类函数。口径说明：`SubAgentResult` 属 A 类定义，按 §1 保留在 `subagent.py` 作两条链路唯一事实源，故 acceptance 对 subagent 的导入只剩 A 类。`subagent._call_subagent_model` 现为别名转发，供 Legacy 循环内部与既有测试的 monkeypatch 目标使用，随 Phase 5 一并移除。

**Phase 2 — Native 补"独立子代理运行"入口**
现在 Native 只有工作台对话级入口（`run_native_workspace_agent`），没有"给定定义 + 任务，跑一次子代理"的接口。
以 `GraphRuntime` 包一个薄入口，供实验执行器与独立运行使用。
完成标志：能在不建会话、不写 messages 表的前提下跑一次 Native 子代理。

**Phase 3 — RSI 实验执行器切 Native（关键）**
`harness_experiment_executor.SubagentCaseExecutor` 改走 Phase 2 的入口（**已于 2026-11-11 提前完成**：直接装配 Native 子代理运行时，不依赖 Phase 2 的会话入口）。
完成标志：同一任务集在基线与候选上都跑 Native，且 RSI 冒烟脚本通过。

**Phase 4 — 工作流 agent 节点切 Native**
`core/nodes/handlers/_agent.py` 是生产链路，迁移要把工作流的变量/step_outputs/审批标记映射到 `AgentExecutionContext`，并保证 `agentResumeSnapshot` 的续跑语义不丢。
完成标志：工作流 agent 节点的现有测试全绿。

**Phase 5 — 删 Gate 与 Legacy 代码**
删 `settings.agent_runtime_backend` 开关、`AgentRuntime`、`run_subagent`，`HarnessAgent` 改指 `GraphRuntime`。

**顺序不可颠倒**：Phase 1 不解耦就先动 C 类，会让 acceptance/judge 一起被拖进迁移；Phase 2 不补入口就先动 Phase 3，实验执行器无处可去。

## 5. 退役前必须确认的三件事

1. **`agentResumeSnapshot` 的续跑能力**。Legacy 用 `resume_snapshot`（含 `forcedContinuations`）支持子代理中断续跑，Native 用 checkpoint + `interrupt`。工作流节点迁移前要验证：长任务中途断连后能否续上，且不重复执行已完成的工具调用。
2. **审批语义对齐**。Legacy 传 `approval_mode`（`risk_only` / `full_access`）与 `approved_tool_call_keys`；Native 用 `interrupt` + `approval_key`。两种模型粒度不同，迁移时不能简单映射成布尔值。
3. **`execution_mode` 的落差**。Native 主图支持 `plan_and_execute`（`todos` / `qianzhi_plan_replans`），但 `build_native_subagent_specs` 强制子代理为 `react`。若直接迁移，工作流里依赖计划续跑的子代理会掉能力——**这是 Phase 4 的前置条件**。

## 6. 本次未做的事

明确说明，避免误读：

- 没有改任何 Legacy 代码，没有删任何调用点。
- 没有建 Phase 2 的 Native 独立入口。
- 本次只在 Native 侧加了步数预算与缓存度量（见 [agent-runtime 调研报告](../research/agent-runtime-开源调研-2026-11-11.md)），并把子代理"预算耗尽"从"失败"改为"未完成、可续"。

## 7. 变更记录

| 日期 | 变更 |
| :--- | :--- |
| 2026-11-11 | 建立本文；完成依赖面实查（6 处 `run_subagent`、3 处 `_call_subagent_model`）；发现 `HarnessAgent` 门面仍走 Legacy |
