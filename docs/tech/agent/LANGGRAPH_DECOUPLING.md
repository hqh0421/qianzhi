# Agent 内核去 LangGraph 依赖：分阶段迁移

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档版本 v2.2｜适用版本：历史 V2（V3 待专项复核）｜状态：**全部完成**（Phase 0、1a、1b、2、3、4 于 86d3b3f3 落地；Phase 5 依赖摘除与守卫反转随 18/FR-1 于 2026-11-17 收口，见[内核稳定性路线](AGENT_KERNEL_STABILITY_ROADMAP.md)）｜更新时间：2026-11-17｜上级入口：[Agent 模块文档索引](README.md)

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
| `engine/hooks.py` | `AgentMiddleware`、`ModelRequest` | **已自研**，零上游依赖（Phase 3） |
| `engine/middleware.py` | `ModelRequest` / `ToolRuntime` / `Command` | **已自研**，零上游依赖（Phase 3） |
| `engine/tools.py` | `StructuredTool`、`InjectedToolCallId` | **已自研**，零上游依赖（Phase 3） |
| `engine/loop.py` | `create_agent` 的控制流 | **已自研**（Phase 3）：仍借上游做图调度与 checkpoint |
| `engine/messages.py` | 消息类型（不含序列化） | 待 Phase 2（见 §4 的依赖修正） |
| `engine/model.py` | `BaseChatModel`、`ChatResult` 系列 | 待 Phase 2（同上） |
| `engine/checkpoint.py` | `AsyncPostgresSaver` | 待 Phase 2 |
| `engine/suspend.py` | `interrupt`、`get_runtime` | 待 Phase 4 |

对外暴露的是我们自己的词汇，Phase 3/4 换实现时调用方零改动：

| 我们的名字 | 今天映射到 | 换名原因 |
| :--- | :--- | :--- |
| `GraphCommand` | `langgraph.types.Command` | 一个类型同时承担 `update=` 与 `resume=` 两种语义，换实现时要拆成两个 |
| `request_approval()` | `interrupt()` | 只表达我们唯一用到的挂起场景：等人工审批 |
| `execution_identity()` | `get_runtime().execution_info` | 语义是"取幂等账本的坐标"，不是"取框架运行时" |
| `build_agent_loop()` | 自研 `AgentLoop`（内部仍用 `StateGraph` 调度） | 我们装配的是循环，不是图 |
| `LoopRequest` | `ModelRequest` | 去掉「system 混在 messages 里」的歧义，并让 ``override`` 只接受我们关心的四个字段 |
| `Middleware` | `langchain.agents.middleware.AgentMiddleware` | 与 `framework.middleware.AgentMiddleware`（Harness 字典式钩子）重名，Native 侧改用自有协议后 grep 不再混淆 |
| `ToolScope` | `ToolRuntime` | 语义是"这次调用的坐标"，只需要调用 ID 与当轮状态 |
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

## 4. Phase 1b（改挂到 Phase 2 之后）：消息类型与模型基类

原计划在 Phase 1 就把消息类型换成自研 `AgentMessage`，后来改口说「并入 Phase 3」。**Phase 3 实做时发现这个判断仍然不对**，真实约束是：

> 上游 checkpointer 用 msgpack + **类型白名单**序列化消息。白名单里只有上游自己的消息类。换掉消息类型的同一刻，checkpoint 就再也读不回来——**消息类型的生死由 Phase 2（自有序列化）决定，不由 Phase 3 决定**。

所以正确的依赖链是 `消息类型 ← checkpoint ← 循环「完全独立」`，而不是「循环与消息类型一起换」。Phase 3 因此只收回了循环的**决策权**，把消息类留在原地：

* 循环不再调用 `create_agent`，模型调用、工具派发、状态回写、钩子顺序都由 `engine/loop.py` 决定；
* 但消息**仍然**是上游类，因为它们要进 checkpoint；
* 模型基类同理：`engine/loop.py` 直接 `await model.bind_tools(tools).ainvoke(messages)`，不再经过图的 `ModelRequest` 包装。

`_call_subagent_model`（RSI judge / acceptance 用）本来就只需要"调一次模型拿文本"，等模型接口反转后可以直接用它——这与 [Legacy 退役计划](../progress/AGENT_RUNTIME_LEGACY_RETIREMENT.md) 的 B 类解耦是同一件事。

## 5. Phase 2：Checkpoint 换自有表（✅ 已完成 2026-11-17）

**做法**：新表 `agent_graph_snapshots`（`thread_id` / `checkpoint_ns` / `checkpoint_id` / `parent_checkpoint_id` / `step` / `schema_version` / `values_json` / `channel_versions_json` / `versions_seen_json` / `metadata_json` / `pending_writes_json` / `created_at`），序列化走显式 JSON（`schema_version` 进行内 payload），不用 msgpack 类型白名单。实现：`engine/checkpoint.py` 的 `QianzhiSnapshotStore`（`BaseCheckpointSaver` 子类）。

**实测发现的三个隐性依赖**（都是只有真跑才暴露的）：

1. **`updated_channels` 是 resume 必需字段**：langgraph 1.2 恢复重放会读它，不序列化就在 langgraph 内部 `KeyError: 0`——文档里完全没写，只有对照 checkpoint dict 全键才发现；
2. **`Interrupt.id` 必须显式保留**：`Interrupt.__init__` 的 id 默认值是 `"placeholder-id"`，重建时不传 id，resume decisions 的键全部对不上 langgraph 内部映射，审批恢复直接断（上游 saver 靠 msgpack serde 自带 id 才没踩）；
3. **pending writes 必须保持 `(task_id, channel, value)` 三元组形态**：resume 重放按 `w[0]`/`w[1]` 索引，存成 dict 会在同一个地方炸。

**双写期**（已落地）：`DualWriteCheckpointStore` 包住上游 saver 与自有快照，两边同写；读优先自有表、缺失回落旧表；两边都有时做轻量比对（step / messages 条数）差异记日志。**上游 saver 与自有快照必须各持独立连接**——共享连接会让上游的 pipeline 模式与快照写互相踩踏（实测 `failed to enter pipeline mode` / `another command is already in progress`）。

**验收**：真实 PostgreSQL 冒烟全绿（`tests/test_agent_checkpoint_snapshots_postgres.py`，独立集成库 Alembic 全量迁移后跑）：跨进程恢复（双连接）、`adelete_thread` 清理、历史回读（顺序/limit/before）、schema_version fail-closed、未知消息类型拒绝、双写回落；chat e2e replay/resume 门禁同步通过。**双写读比对口径**：上游 saver 直呼时 `messages` channel 不进 `channel_values`（blob 机制在图内往返），比对只对 JSON 原生 channel 有效——不可比对不告警，不是漏报。

**消息类仍为上游类**：Phase 1b（消息类型自研）此刻已解锁——白名单约束已随自有序列化消失。

**风险**：历史会话读不回来。缓解：双写期的旧表是退路；`schema_version` 进表头，迁移脚本可回放。

## 6. Phase 3（已完成）：自研执行循环与钩子

**做法**：`engine/loop.py` 用两个节点（`agent` / `tools`）拼出唯一需要的拓扑。一步 = 调模型 → 有 `tool_calls` 就并发执行 → 结果作为 `ToolMessage` 追加 → 再调模型；没有 `tool_calls` 就收尾。

**为什么不写成一个大节点**：上游 `interrupt` 的恢复语义是「把当前节点从头重跑」。整个循环塞进一个节点，重放会把已发生的模型调用与工具副作用一起重做一遍。所以循环仍然拆成两个节点交给上游调度：**控制流归我们，持久化与挂起暂借上游**，这两件事分别在 Phase 2 / Phase 4 收回。

同一次改造里删掉了 `harness/graph_hooks.py`——那是「规范钩子 → 图内中间件」的适配层。循环现在直接调用 `engine.hooks.apply_hooks()`，业务能力（`PatchToolCallsMiddleware` / `ContextMiddleware` / `SummarizationMiddleware`）一行未改。

**同时收回了三件上游概念**：

| 上游 | 我们的替代 | 换掉的实际收益 |
| :--- | :--- | :--- |
| `ModelRequest` | `LoopRequest` | 显式区分 `messages` / `system_message`，不再靠 `override(system_prompt=...)` 的弃用路径 |
| `ToolRuntime` + `InjectedToolCallId` 反射注入 | `ToolScope` + 协程第二参数 | **工具 schema 里不再出现 `qianzhi_call_id`**（见下） |
| `TodoListMiddleware` 继承 | `Middleware` 基类 + 显式通道声明 | 计划契约不再被上游的 `state_schema` 机制绑住 |

**顺手修掉的一个真实缺陷**：调用 ID 原先是 `Annotated[str, InjectedToolCallId]`，靠上游反射注入，副产品是 `args_schema` 里多出一个**必填**的 `qianzhi_call_id`。模型会看到它、试图编造它，而真实值由上游覆写——白占前缀 token，还把模型注意力引到一个它改不了的字段上。改成显式参数后，线上报文的工具定义里只剩下模型真正该填的字段。这条由 `tests/test_agent_loop_contract.py::test_tool_schema_never_exposes_the_injected_call_id` 钉住。

**必须原样保留的三个既有语义**（都是踩过坑才有的）：

1. `HostModelBoundary`：硬限不抛异常，返回无 `tool_calls` 的 `AIMessage` 收尾——抛异常会带走整轮消息历史与已完成的工具结果。
2. 软限只在消息**末尾**追加提示，绝不改 system 开头——动开头等于把整会话缓存作废。
3. `RequiredPlanMiddleware` 的 fail-closed 契约：未建计划不许执行、未完成全部 todo 不许收尾、每完成一步必须有执行证据。`after_model` 注入的工具结果必须让**路由**看到，否则违规调用还是会被真的执行一次。

**验收**：全量后端 **1252 passed / 14 skipped**（改造前 1244，新增 8 条循环契约测试）。新增测试锁定的是"错了不会报错、只会慢慢变贵或变错"的性质：调用 ID 不进 schema、结果按 ID 配对（并发下也不串）、system 提示词不落状态且钩子看不到、中间件链首元素最外层、未声明工具必须报错。

**未验证**：真实模型联调、真实 PostgreSQL 端到端。所有结论都来自内存 checkpointer + 假模型。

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
      ├──> Phase 1a (报文格式) ✅
      │
      ├──> Phase 3 (执行循环 / 钩子 / 中间件 / 工具) ✅  ← 只收回控制流
      │
      └──> Phase 2 (checkpoint + 自有序列化) ──> Phase 1b (消息类 + 模型基类)
                                                  │
                                                  └──> Phase 4 (挂起恢复) ──> Phase 5 (摘依赖)
```

* **Phase 1a 先行**：它决定字节，且完全不依赖其它阶段，收益最快、回滚最容易。
* **Phase 3 可以与 Phase 2 并行**（本次即如此）：循环只决定「下一步走哪」，快照格式与它无关。代价是循环仍要借上游做调度。
* **Phase 1b 必须跟在 Phase 2 之后**：消息类的生死由序列化白名单决定，这一条是本次实做才确认的（见 §4）。
* **Phase 4 必须在 Phase 2 之后**：恢复要写「待审批」到快照里，没有自有快照就没有地方落这个状态。

**Phase 3 的前置条件（2026-11-11 已满足）**：先统一钩子协议。改造前 `framework.middleware.AgentMiddleware`（字典式）与 `hooks.GraphMiddleware`（图内）是两套基类，同一个能力只能长在其中一边——这正是 `ContextMiddleware` / `PatchToolCallsMiddleware` / `FilesystemMiddleware` 三个文件写好了却**从未被实例化**的原因。

规范协议现已按「报文视图 + 补丁」（`engine/hooks.py`）与「循环中间件」（`engine/middleware.py`）拆成两条通道，业务能力只按协议写一遍，由循环直接消费，中间不再有适配层。详见 [Harness 装配与钩子协议](HARNESS_STACK.md)。

**每一步都可以单独发版、单独回滚**——这正是 Phase 0 立边界的意义：回滚只需要改边界层一个文件，不需要回退整仓。Phase 1a 更是把「回滚」压缩到一个模块：`wire.py` 换回上游转换器即可，其余代码零改动。
