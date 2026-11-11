# Agent 内核去 LangGraph 依赖：分阶段迁移

> 文档版本 v2.0｜适用版本：V2｜状态：Phase 0 已完成，Phase 1-5 待启动｜更新时间：2026-11-11｜上级入口：[Agent 模块文档索引](README.md)

## 1. 结论先说

**不是"换框架"，是把内核收回来自己实现。** 要收回的只有三样东西，其余都是可以继续借用的普通库：

| 要收回的 | 为什么不能交出去 | 今天的实现者 |
| :--- | :--- | :--- |
| **执行循环** | 模型→工具→观察的每一轮都要能插入预算判定、停滞检测、前缀缓存保护；这些是我们的护栏，节奏不能由上游决定 | `langchain.agents.create_agent` |
| **Checkpoint 格式** | 一旦上游改序列化，历史会话就读不回来。我们已有 `agent_runtime_state` / `agent_tool_executions` 两套账本，再叠一套不可控格式是纯负债 | `langgraph.checkpoint.postgres` |
| **挂起/恢复语义** | "审批中途挂起、恢复后重放"直接决定副作用会不会重复发生，属于正确性问题，不是框架偏好 | `langgraph.types.interrupt` |

**不该做的**：自研通用图引擎（任意拓扑、边条件、子图、map-reduce）。千智的 Agent 只有一条线性循环，图能力是过度供给；照抄只会把上游的复杂度搬进自己家。

## 2. Phase 0（已完成）：先立边界，再谈替换

改造前实测的耦合面（`grep` + AST 双查，非推断）：

| 指标 | 数值 |
| :--- | :--- |
| 直接依赖上游的文件 | 7 个 |
| 上游 import 语句 | 23 条 |
| 上游符号 | 26 个 |
| 分布 | `langgraph.types` 3 处、`langgraph.runtime` 1 处、`langgraph.checkpoint` 1 处、`langchain.agents.*` 5 处、`langchain_core.*` 8 处 |

新增 `app/core/agent/engine/` 作为唯一边界层，按**未来要重写的那一块**切分，而不是按上游包结构切分：

| 模块 | 收口的上游能力 | 计划替换 |
| :--- | :--- | :--- |
| `engine/messages.py` | 消息类型、`convert_to_openai_messages/tool` | Phase 1 |
| `engine/model.py` | `BaseChatModel`、`ChatResult` 系列 | Phase 1 |
| `engine/tools.py` | `StructuredTool`、`InjectedToolCallId` | Phase 1 |
| `engine/checkpoint.py` | `AsyncPostgresSaver` | Phase 2 |
| `engine/loop.py` | `create_agent`、`AgentState`、`Command` | Phase 3 |
| `engine/hooks.py` | `AgentMiddleware`、`TodoListMiddleware`、`ModelRequest` | Phase 3 |
| `engine/suspend.py` | `interrupt`、`get_runtime` | Phase 4 |

对外暴露的是我们自己的词汇，Phase 3/4 换实现时调用方零改动：

| 我们的名字 | 今天映射到 | 换名原因 |
| :--- | :--- | :--- |
| `GraphCommand` | `langgraph.types.Command` | 一个类型同时承担 `update=` 与 `resume=` 两种语义，换实现时要拆成两个 |
| `request_approval()` | `interrupt()` | 只表达我们唯一用到的挂起场景：等人工审批 |
| `execution_identity()` | `get_runtime().execution_info` | 语义是"取幂等账本的坐标"，不是"取框架运行时" |
| `build_agent_loop()` | `create_agent()` | 我们装配的是循环，不是图 |
| `GraphMiddleware` | `langchain.agents.middleware.AgentMiddleware` | 与 `framework.middleware.AgentMiddleware`（Harness 字典式钩子）重名，Native 侧改名后 grep 不再混淆 |
| `PostgresCheckpointStore` | `AsyncPostgresSaver` | 去掉"saver"这个上游专有概念 |

**Phase 0 结果**：`app/` 下直连导入数 = **0**；agent 相关测试 `425 passed / 13 skipped` 与改造前逐条一致，另加 6 条边界守卫测试（合计 `431 passed / 13 skipped`）。

守卫是真的会失败的：`tests/test_agent_engine_boundary.py` 用 AST 扫描而非 grep（注释和文档字符串里的 "langgraph" 不算违规），并反向断言"边界层必须仍在承载上游"——如果哪天上游真被摘干净，这条会失败，提醒同步更新本文章节，而不是让文档烂掉。

## 3. Phase 1：消息与模型层脱离 `langchain_core`

**做法**：自研 `AgentMessage`（`role` / `content` / `tool_calls` / `tool_call_id` / `usage`），`to_openai_*` 直接按 provider 协议序列化；`model_adapter` 不再继承 `BaseChatModel`，`ModelProvider` 直接就是内核模型接口。

**唯一真正的风险**：**序列化必须逐字节一致**。前缀缓存按 (tools, system, messages) 的连续字节匹配，字段顺序、`arguments` 是 JSON 字符串还是对象、空字段是否省略、多模态块的结构，任何一处措辞变化都会让**存量会话的缓存全部失效**，成本是每个会话首轮全量计费。

**验收**：`tests/test_agent_wire_golden.py` + `tests/fixtures/agent_openai_wire_golden.json` 全绿，diff 为空。这份基线**已提前建好**（不等 Phase 1 动手），锁的是线上报文的**文本**而不是解析后的结构：assistant 消息里 `tool_calls` 排在 `content` 之前的真实键序、`arguments` 是带默认分隔符的 JSON 字符串、工具的 `properties → required → type` 顺序。另有三条硬不变量不受快照保护、单独断言：`usage_metadata` 不得进入线上报文（否则缓存每轮失效）、`arguments` 必须是字符串、空 `content` 必须保留。

改这份基线等于宣布"存量会话缓存全部作废"，必须是显式决定。重建方式：`UPDATE_AGENT_WIRE_GOLDEN=1 pytest tests/test_agent_wire_golden.py`，然后逐条 review `git diff`。

**顺带的收益**：`_call_subagent_model`（RSI judge / acceptance 用）本来就只需要"调一次模型拿文本"，可以用新接口直接替换，不必挂在 `subagent` 模块下——这与 [Legacy 退役计划](../progress/AGENT_RUNTIME_LEGACY_RETIREMENT.md) 的 B 类解耦是同一件事，应合并推进。

## 4. Phase 2：Checkpoint 换自有表

**做法**：新表 `agent_graph_snapshots`（`thread_id` / `checkpoint_id` / `parent_id` / `step` / `values_json` / `pending_writes_json` / `schema_version` / `created_at`），序列化走显式 Pydantic schema，不用 msgpack 类型白名单。

**双写期**（必须经历，不能一步切）：新表写、旧表照写；读优先新表，同时读旧表做一致性比对，差异只记日志不阻断。观察一个发版周期无差异后再摘旧表。

**验收**：真实 PostgreSQL 冒烟（对齐 `scripts/smoke_rsi_judge_pg.py` 的做法，不用 sqlite/mock），覆盖：跨进程恢复、`adelete_thread` 清理半程状态、历史快照回读、schema 版本回滚。

**风险**：历史会话读不回来。缓解：双写期的旧表是退路；`schema_version` 进表头，迁移脚本可回放。

## 5. Phase 3：自研执行循环与钩子

**做法**：`run_loop` 只做三件事——调模型、若有 `tool_calls` 并发执行、结果作为 `ToolMessage` 追加后回到第一步；无 `tool_calls` 收尾。钩子只留三个点：`wrap_model_call`（改写请求）、`after_model`（校验/纠偏）、`wrap_tool_call`（包一层）。

**必须原样保留的三个既有语义**（都是踩过坑才有的，不能因为重写而丢失）：

1. `HostModelBoundary`：硬限不抛异常，返回无 `tool_calls` 的 `AIMessage` 收尾——抛异常会带走整轮消息历史与已完成的工具结果。
2. 软限只在消息**末尾**追加提示，绝不改 system 开头——动开头等于把整会话缓存作废。
3. `RequiredPlanMiddleware` 的 fail-closed 契约：未建计划不许执行、未完成全部 todo 不许收尾、每完成一步必须有执行证据。

**验收**：`evals/upstream_alignment` 双跑对比——同一 prompt、同一 mock 工具序列下，自研循环与上游图产出的消息序列逐条比对；RSI 的成对盲评链路（`harness_experiment_executor`）作为端到端回归。

## 6. Phase 4：自研挂起与恢复（风险最高，放最后）

**做法**：

- 挂起 = 写 `pending_approval`（`thread_id` / `step` / `call_id` / `approval_key` / payload）+ 快照，返回 `waiting_approval`；
- 恢复 = 读 pending → 校验 `approval_key` → 从该 step 重放，工具入口先查 pending，命中则直接取决定、不再触发挂起。

**必须写成断言的两条顺序**（今天只写在注释里，自研时会成为 bug 源）：

1. 审批发生在**副作用账本落库之前**（`host_tools.adapt_tool` 里 `request_approval` 先于 `persistence_lease.execute_tool`）。顺序反了，重放就会重复产生外部效果。
2. 审批发生在**业务事务之外**。放进事务里，挂起会连带回滚已提交的中间结果。

**验收**：现有审批相关测试全绿 + 新增"挂起→进程重启→恢复"用例，且断言账本里没有重复 executed 记录。

## 7. Phase 5：摘依赖

`pyproject.toml` 移除 `langgraph` 与 `langgraph-checkpoint-postgres`；守卫测试从 `app/` 扩到全仓（含 `evals/`、`examples/`）。

`NATIVE_GRAPH_RUNTIME.md` 与 `POSTGRES_PERSISTENCE.md` 需重写：它们现在描述的是"可选上游执行路径的适配边界"，Phase 5 之后上游不存在了，这两份文档要么改成内核实现说明，要么并入 `AGENT_THREE_LAYER_ARCHITECTURE.md`。

## 8. 阶段依赖与顺序约束

```
Phase 1 (消息/模型)
      │
      ├──> Phase 2 (checkpoint) ──┐
      │                           ├──> Phase 3 (循环/钩子) ──> Phase 4 (挂起恢复) ──> Phase 5 (摘依赖)
      └──> 可与 Phase 2 并行       ┘
```

Phase 1 必须先行：Phase 2 存的快照里就是消息，消息模型没定，快照 schema 也定不下来。
Phase 3 与 Phase 4 不可并行：恢复语义嵌在循环的每一步边界里，循环没定，挂起点就没有锚。

**每一步都可以单独发版、单独回滚**——这正是 Phase 0 立边界的意义：回滚只需要改边界层一个文件，不需要回退整仓。
