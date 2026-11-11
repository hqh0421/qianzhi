# Agent 内核去 LangGraph 依赖：分阶段迁移

> 文档版本 v2.0｜适用版本：V2｜状态：Phase 0、Phase 1a 已完成；Phase 3 前置（钩子协议）已满足｜更新时间：2026-11-11｜上级入口：[Agent 模块文档索引](README.md)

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

| 模块 | 收口的上游能力 | 状态 |
| :--- | :--- | :--- |
| `engine/wire.py` | `convert_to_openai_messages/tool` | **已自研**，零上游依赖（Phase 1a） |
| `engine/messages.py` | 消息类型（不含序列化） | 待 Phase 3 |
| `engine/model.py` | `BaseChatModel`、`ChatResult` 系列 | 待 Phase 1b/3 |
| `engine/tools.py` | `StructuredTool`、`InjectedToolCallId` | 待 Phase 3 |
| `engine/checkpoint.py` | `AsyncPostgresSaver` | 待 Phase 2 |
| `engine/loop.py` | `create_agent`、`AgentState`、`Command` | 待 Phase 3 |
| `engine/hooks.py` | `AgentMiddleware`、`TodoListMiddleware`、`ModelRequest` | 待 Phase 3 |
| `engine/suspend.py` | `interrupt`、`get_runtime` | 待 Phase 4 |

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

## 3. Phase 1a（已完成）：报文格式归自己

**做法**：`engine/wire.py` 自己实现 `to_openai_messages` / `to_openai_tool`，不再调用上游的 `convert_to_openai_*`。这个模块**零上游依赖**（纯标准库），由守卫测试保证它不会再长回去。

**为什么先做这一块**：这段代码决定请求体的字节。前缀缓存按 (tools, system, messages) 的连续字节匹配，任何字段增删、键序调整、分隔符变化都会让存量会话缓存整体失效。把它交给上游，等于一次 patch 升级就可能静默换掉格式。

**规则来自实测，不是照抄文档**。三条看一眼代码根本发现不了的：

1. assistant 消息里 `tool_calls` 排在 `content` **之前**（真实键序）；
2. `arguments` 是 JSON **字符串**，用 `", "` / `": "` 带空格的默认分隔符；
3. 纯文本块列表会被拼成一个字符串（`\n` 连接），只要有一个非文本块就整体保留成列表。

**验收**：`tests/test_agent_wire_golden.py` + `tests/fixtures/agent_openai_wire_golden.json`。基线锁的是线上报文的**文本**而非解析后的结构，覆盖 3 段会话形状 + 6 条转换规则 + 4 种工具 schema（嵌套/扁平/dict 透传/schema 覆盖）。另有 5 条硬不变量不受快照保护、单独断言：`usage_metadata` 不得进入报文、`ToolMessage.status` 与 `message.id` 属记账信息、`arguments` 必须是字符串、空 `content` 必须保留、name 只在有值时出现。

**我们与上游的两处不同，都在测试里显式列出**：

| 差异 | 选择 | 理由 |
| :--- | :--- | :--- |
| `Optional[Nested]` 展开成 `anyOf` 后内联的分支里，上游会残留 `title` | **统一剥干净** | 上游那是实现路径的副产品。照抄它的不一致，下次有人"顺手修一下"就会静默换字节。实测当前没有任何工具入参是这个形状，所以今天零成本 |
| dict 形式的 `content` 被上游消息类在构造时转成 Python repr（`{'ok': True}`） | **不在 wire 修** | 它到不了这一层，是消息类型的毛病，Phase 3 随自研消息类一并解决。跑到 wire 里做兼容转换既看不到问题也没意义 |

**Phase 1a 结果**：`app/` 下调用上游转换器的位置 = **0**，`wire.py` 零上游依赖（守卫测试断言它是纯标准库）；全量后端 **1207 passed / 14 skipped**，其中 14 条专门守线上格式。两处与上游的差异都写进了测试，不是靠注释约定。

## 4. Phase 1b（并入 Phase 3）：消息类型与模型基类

原计划在 Phase 1 就把消息类型换成自研 `AgentMessage`。**实测后修正**：`create_agent` 与中间件的接口就是这些类型，先换类型等于同时改接口与实现，出问题无法定位。所以拆开——`model`（`BaseChatModel`）与 `messages`（消息类）都挪到 Phase 3，跟执行循环一起换。

合并推进的收益不变：`_call_subagent_model`（RSI judge / acceptance 用）本来就只需要"调一次模型拿文本"，等模型接口反转后可以直接用它，不必挂在 `subagent` 模块下——这与 [Legacy 退役计划](../progress/AGENT_RUNTIME_LEGACY_RETIREMENT.md) 的 B 类解耦是同一件事。

## 5. Phase 2：Checkpoint 换自有表

**做法**：新表 `agent_graph_snapshots`（`thread_id` / `checkpoint_id` / `parent_id` / `step` / `values_json` / `pending_writes_json` / `schema_version` / `created_at`），序列化走显式 Pydantic schema，不用 msgpack 类型白名单。

**双写期**（必须经历，不能一步切）：新表写、旧表照写；读优先新表，同时读旧表做一致性比对，差异只记日志不阻断。观察一个发版周期无差异后再摘旧表。

**验收**：真实 PostgreSQL 冒烟（对齐 `scripts/smoke_rsi_judge_pg.py` 的做法，不用 sqlite/mock），覆盖：跨进程恢复、`adelete_thread` 清理半程状态、历史快照回读、schema 版本回滚。

**风险**：历史会话读不回来。缓解：双写期的旧表是退路；`schema_version` 进表头，迁移脚本可回放。

## 6. Phase 3：自研执行循环与钩子

**做法**：`run_loop` 只做三件事——调模型、若有 `tool_calls` 并发执行、结果作为 `ToolMessage` 追加后回到第一步；无 `tool_calls` 收尾。钩子只留三个点：`wrap_model_call`（改写请求）、`after_model`（校验/纠偏）、`wrap_tool_call`（包一层）。

**必须原样保留的三个既有语义**（都是踩过坑才有的，不能因为重写而丢失）：

1. `HostModelBoundary`：硬限不抛异常，返回无 `tool_calls` 的 `AIMessage` 收尾——抛异常会带走整轮消息历史与已完成的工具结果。
2. 软限只在消息**末尾**追加提示，绝不改 system 开头——动开头等于把整会话缓存作废。
3. `RequiredPlanMiddleware` 的 fail-closed 契约：未建计划不许执行、未完成全部 todo 不许收尾、每完成一步必须有执行证据。

**验收**：`evals/upstream_alignment` 双跑对比——同一 prompt、同一 mock 工具序列下，自研循环与上游图产出的消息序列逐条比对；RSI 的成对盲评链路（`harness_experiment_executor`）作为端到端回归。

## 7. Phase 4：自研挂起与恢复（风险最高，放最后）

**做法**：

- 挂起 = 写 `pending_approval`（`thread_id` / `step` / `call_id` / `approval_key` / payload）+ 快照，返回 `waiting_approval`；
- 恢复 = 读 pending → 校验 `approval_key` → 从该 step 重放，工具入口先查 pending，命中则直接取决定、不再触发挂起。

**必须写成断言的两条顺序**（今天只写在注释里，自研时会成为 bug 源）：

1. 审批发生在**副作用账本落库之前**（`host_tools.adapt_tool` 里 `request_approval` 先于 `persistence_lease.execute_tool`）。顺序反了，重放就会重复产生外部效果。
2. 审批发生在**业务事务之外**。放进事务里，挂起会连带回滚已提交的中间结果。

**验收**：现有审批相关测试全绿 + 新增"挂起→进程重启→恢复"用例，且断言账本里没有重复 executed 记录。

## 8. Phase 5：摘依赖

`pyproject.toml` 移除 `langgraph` 与 `langgraph-checkpoint-postgres`；守卫测试从 `app/` 扩到全仓（含 `evals/`、`examples/`）。

`NATIVE_GRAPH_RUNTIME.md` 与 `POSTGRES_PERSISTENCE.md` 需重写：它们现在描述的是"可选上游执行路径的适配边界"，Phase 5 之后上游不存在了，这两份文档要么改成内核实现说明，要么并入 `AGENT_THREE_LAYER_ARCHITECTURE.md`。

## 9. 阶段依赖与顺序约束

```
Phase 0 (边界层) ✅
      │
      ├──> Phase 1a (报文格式) ✅      可与 Phase 2 并行
      │
      └──> Phase 2 (checkpoint) ──┐
                                  ├──> Phase 3 (循环/钩子 + 消息类 + 模型基类) ──> Phase 4 (挂起恢复) ──> Phase 5 (摘依赖)
                                  │
                                  └──> Phase 1b 并入此处
```

* **Phase 1a 先行**：它决定字节，且完全不依赖其它阶段，收益最快、回滚最容易。
* **Phase 1b 并入 Phase 3**：消息类型是执行循环的接口，换类型必须和换循环一起做。
* **Phase 2 可与 Phase 1a 并行**：快照存的是消息「值」而不是消息「类」，序列化到 JSON 即可，不依赖消息类型归属。
* **Phase 3 与 Phase 4 不可并行**：恢复语义嵌在循环的每一步边界里，循环没定，挂起点就没有锚。

**Phase 3 的前置条件（2026-11-11 已满足）**：先统一钩子协议。改造前 `framework.middleware.AgentMiddleware`（字典式）与 `hooks.GraphMiddleware`（图内）是两套基类，同一个能力只能长在其中一边——这正是 `ContextMiddleware` / `PatchToolCallsMiddleware` / `FilesystemMiddleware` 三个文件写好了却**从未被实例化**的原因。

现在规范协议已在 `engine/hooks.py` 落地（`ModelCall` / `HookPatch` / `HarnessHook`，零上游依赖），业务能力只按协议写一遍，经 `harness/graph_hooks.py` 适配进图。**自研循环的直接收益因此变得具体**：Phase 3 只要让新循环直接消费 `HarnessHook`，`graph_hooks.py` 这一个文件即可删除，业务侧零改动。详见 [Harness 装配与钩子协议](HARNESS_STACK.md)。

**每一步都可以单独发版、单独回滚**——这正是 Phase 0 立边界的意义：回滚只需要改边界层一个文件，不需要回退整仓。Phase 1a 更是把「回滚」压缩到一个模块：`wire.py` 换回上游转换器即可，其余代码零改动。
