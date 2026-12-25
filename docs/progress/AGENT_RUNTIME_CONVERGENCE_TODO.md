# Agent 运行时收敛专项：只保留 Native 引擎（未闭环台账）

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 状态：**任务一、任务二已完成**（2026-11-12）；**任务三仍待执行**（后续单独立项）
> 决策依据见本文末尾；执行环境：v2 分支任意机器，本文件为唯一执行清单。

## 1. 背景与决策

v2 当前并存两套 agent 引擎，由 `AGENT_RUNTIME_BACKEND` 开关分流（工作台对话链路）：

| | Legacy 引擎 | Native 引擎 |
|---|---|---|
| 核心文件 | `backend/app/core/agent/runtime.py`（手写 while 循环）+ `subagent.py` | `backend/app/core/agent/graph_runtime.py` + `framework/native_subagents.py` + `services/workspace_agent/native_runtime_service.py` |
| 架构路线 | 自研单循环执行器（同类：smolagents、早期 AutoGPT、Dify 自定义执行器） | 图状态机编排 + 子代理上下文隔离（同类：LangGraph + Claude Code / deepagents 子代理模式） |
| 现状 | 仅作工作台对话的回滚开关保留 | **默认引擎**（config 默认 native，compose 默认 native），模块 16 RSI harness 建在其上 |

**决策（2026-11-11）：保留 Native，Legacy 退场。** 理由：v2 主线在 Native 上；双份维护成本已被预算 bug 实锤（同一能力修两遍）；图编排的断点恢复/审批中断/持久化是框架原生能力。

> **后续补充（2026-11-11）**：上表末条「图编排是框架原生能力」只解释了当时为何选 Native，不代表要长期绑定上游。同期已决定**逐步收回执行内核**（复用、发布节奏、缓存字节序、挂起语义都要自主可控），见[去 LangGraph 依赖](../tech/agent/LANGGRAPH_DECOUPLING.md)。两条决策不冲突：先收敛到单一引擎，再把该引擎的内核换成自己的。Phase 0 边界层已落地，双引擎收敛不需要等待内核替换完成。

## 2. 任务一：工作台对话链路收敛 native-only（本轮做）

> **已完成（2026-11-12）**：`AGENT_RUNTIME_BACKEND` 开关全仓清零（config/main/runtime_service/handler + compose + 两处 .env.example + 6 个测试文件同步改写，全量 pytest 1250 passed）。两处勘误：
> 1. 原 spec 说 handler 169 行分支删除——已按 spec 落地（native 提示词构建改为无条件路径）。
> 2. **退役文档 §2.1 调用点 3 的评估有误**：`runtime_service.py` 的 specialist 快路径 `run_subagent`（约 120 行）**并不在开关后面**——native/legacy 都会走。本次只删了回滚开关，快路径行为未动；它是遗留的 C 类调用点，归入后续退役阶段处理。

删除对话入口的 legacy 分支与回滚开关，工作台对话只走 native。

改动点（按文件）：

1. `backend/app/services/workspace_agent/runtime_service.py`
   - 第 311 行附近：`if settings.agent_runtime_backend == "native":` 分流删除，只保留 native 路径（`run_native_workspace_agent` 一支）；
   - 清理因此不再使用的 legacy 导入（第 19、25~26 行附近的 `from app.core.agent.runtime import ...`、`run_subagent`、`resolve_subagent_execution_strategy` 等，按实际引用判断）。
2. `backend/app/services/agent_chat_handlers/workspace_agent_handler.py`
   - 第 169 行附近：`if settings.agent_runtime_backend == "native":` 分支删除，native 逻辑改为无条件路径。
3. `backend/app/main.py`
   - 第 46~50 行：`start_agent_runtime_resources` 中 legacy 分支（`return False` + warning 日志）删除。
4. `backend/app/config.py` 第 92 行
   - 删除 `agent_runtime_backend: Literal["legacy", "native"] = "native"` 字段；
   - 同步删除 `docker/docker-compose.yaml` 第 127 行 `AGENT_RUNTIME_BACKEND` 环境变量（`docker-compose.bundle.yaml` 若有也删）；
   - 若 pydantic 对残留 env 报错，确认 settings extra 策略；更稳妥是 env 与字段同删。
5. 测试同步
   - `grep -rn "agent_runtime_backend\|AGENT_RUNTIME_BACKEND" backend/ docker/ scripts/` 清零（文档除外）；
   - 回归：`backend/.venv/Scripts/python -m pytest backend/tests -x -q`（至少跑 native 相关 + test_deploy_bootstrap_config.py）。

**注意：本任务只动"工作台对话"入口。Legacy `AgentRuntime` 仍被下面两个入口直接使用，本轮不删、不能删：**

- Workflow Copilot：`backend/app/services/copilot/runtime_service.py`（第 10、46 行直接实例化 `AgentRuntime`）
- 通用 Agent API：`backend/app/api/v1/agent.py`（第 25 行导入；`/runtime/run` 第 347 行、`/runtime/resume` 第 425 行）

## 3. 任务二：Native 委派补 max_steps 预测步数（方案 A，本轮做）

> **已完成（2026-11-12）**。落地形态与原 spec 的文件指认略有出入，以实际为准：
> - 预算收紧语义**单点收口**在 `graph_runtime._resolve_step_budget`：`context.step_budget_override` 有值时 `min(definition.max_steps, max(1, override))`，任何调用方都放大不了；
> - `AgentExecutionContext` 新增 `step_budget_override: int | None`（contracts.py），委派工具 `NativeSubAgentInput.max_steps`（1~50 描述、schema 不做范围拦截）在 `native_subagents.execute` 按 Legacy 语义解析：`max(1, min(50, int(raw)))`，非法值回落默认预算；
> - 不需要按调用重建子代理 runtime——override 经 child_context 注入，预建 runtime 直接生效，interrupt 续跑沿用同一预算；
> - 测试：`test_agent_native_subagents.py` 参数化 4 例（3→3 / 50→定义值 / 0→1 / 999→50 再被定义值收紧）。

恢复 Legacy 已有的"委派时预测子代理步数"能力（v1 行为），用户明确要求。

- 改动位置：
  - `backend/app/core/agent/framework/host_tools.py`：委派工具的输入 schema 增加可选 `max_steps`（integer，可选参数，tool 描述写明"预测该子任务所需模型步数"）；
  - `backend/app/core/agent/framework/native_subagents.py`：接收并传给子代理运行；钳位语义照抄 Legacy —— `max_steps = min(max(1, 请求值), 50)`，再与子代理定义值取 `min`（**只能收紧、不能放宽**）。
- Legacy 参照实现（只读参考，不引入依赖）：
  - `backend/app/core/agent/runtime.py` 第 1668 行附近（钳 1~50）；
  - `backend/app/core/agent/subagent.py` 第 233~254 行附近（override 与定义值取 min 的收紧语义）。
- 不做（明确排除）：方案 B（`RemainingSteps` 剩余步数注入）暂不实施，后续可选。
- 测试：
  - `backend/tests/test_agent_native_subagents.py` 增加：①委派带 `max_steps=3` 时子代理实际步数上限为 3；②请求值大于定义值时被收紧为定义值；③非法值（0 / 999）被钳位。
  - `backend/tests/test_workspace_agent_native_backend.py` 回归。

## 4. 任务三：彻底退场 Legacy（后续单独立项，今晚不做）

前置：Workflow Copilot 与 Agent API 迁移到 native 引擎之后，才能物理删除 `runtime.py` 手写循环。

- 待迁移入口：`services/copilot/runtime_service.py`、`api/v1/agent.py` 的 `/runtime/run`、`/runtime/resume`；
- **共享件保留不删**（两边共用的数据结构与执行件，不是引擎本身）：
  - `core/agent/subagent.py`：`SubAgentDefinition`、`SubAgentRegistry`、`run_subagent`、`_call_subagent_model`（native_subagents、harness、copilot_service、nodes handler 都在用）；
  - `core/agent/subagent_strategy.py`、`subagent_tooling.py` 同理保留；
- 删除范围届时再评估：`runtime.py` 主循环、`acceptance.py` 对 `_call_subagent_model` 的依赖等。

## 5. 决策依据存档

- 2026-11-11 会话结论：v1 时代"超级智能体排任务预测子代理步数"的逻辑只存在于 Legacy（委派工具可选 `max_steps` 钳 1~50、`max_steps_override` 与定义值取 min）；Native 重写时未移植，导致本地/生产（默认 native）丢失该行为。
- 同日已完成的相关修复（已在本次提交中）：native 子代理步数耗尽/内部失败降级为工具结果不炸对话（`native_subagents.py` + `native_runtime_service.py` 引导文案，16 tests passed）。
