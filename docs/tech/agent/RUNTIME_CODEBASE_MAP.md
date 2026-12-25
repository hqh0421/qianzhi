# Runtime 代码架构地图（代码架构梳理）

> 文档版本 v1.0｜对应架构规范：[多 Agent Actor 架构](MULTI_AGENT_ACTOR_ARCHITECTURE.md)、[V2 决策 7 · 执行范式双轨制](../../prd/modules/README.md)｜更新时间：2026-11-18｜上级入口：[Agent 模块文档索引](README.md)

文档职责：runtime 代码的模块→职责→文件→测试映射，作为"架构 vs 代码一致性"的对账载体。对照结论（2026-11-18）：**单 Agent ReAct while 与多 Agent Actor 监督树两层全部有代码落地且测试锁定**；结构化结果契约降级为演进项（消费者是模型与事件表，文本形态当前够用）。

## 1. 分层总览

```text
backend/app/core/agent/
├── engine/          ← 内核（零上游，Phase 1b/2/4/5）：循环/消息/模型契约/快照/挂起/流式
├── framework/       ← 编排契约与适配：定义/模型适配/子代理/计划/压缩/宿主工具网关
├── harness/         ← 装配栈与钩子（唯一装配点）
├── graph_runtime.py ← GraphRuntime：run/resume/retry/replay_from/history + 证据门
├── postgres_persistence.py ← 租约/fencing/账本/outbox/准入队列（durable execution）
├── subagent.py      ← 子代理执行引擎（Actor 实例运行时）
├── native_response.py ← 投影层（内核结果 → 平台响应/审批卡）
├── observability.py ← OTel GenAI 镜像（默认关）
└── streaming.py     ← token 流式 sink（19/FR-6）
```

## 2. 单 Agent（ReAct while + Harness）模块映射

| 模块 | 职责 | 核心文件 | 测试 |
|---|---|---|---|
| 执行循环 | 线性 while 步进（agent↔tools 两态）、并发工具派发、收尾否决门、回放分支、挂起快照 | `engine/loop.py` | `test_agent_loop_contract.py`、`test_agent_finish_gate.py` |
| 消息/报文 | 自有消息 dataclass + OpenAI wire 序列化（字节稳定） | `engine/messages.py`、`engine/wire.py` | `test_agent_wire_golden.py` |
| 模型契约 | `ChatModelBase`（ainvoke 必选 + astream 可选）、QianzhiChatModel 适配 | `engine/model.py`、`framework/model_adapter.py` | `test_agent_model_adapter.py` |
| 挂起/恢复 | `SuspendApproval` + 决策重放 + execution_identity 幂等坐标 | `engine/suspend.py`、`engine/loop.py` | `test_agent_approval_resume.py` |
| 快照存储 | 自有表 `agent_graph_snapshots` + 版本迁移链（断号/越版拒） | `engine/checkpoint.py` | `test_snapshot_version_migration.py` |
| 预算/收尾 | HostModelBoundary（软限 nudge/硬限终止）+ plan_step_budget | `graph_runtime.py`、`harness/budget.py` | `test_native_budget_boundary.py` |
| 计划契约 | RequiredPlanMiddleware（fail-closed 计划门）+ 收尾否决引导 | `framework/required_plan.py` | `test_agent_required_plan.py` |
| 压缩 | SummarizationMiddleware（近真旧压抽取式） | `harness/middleware/summarization.py` | 对照结论 `COMPACTION_ALIGNMENT_NOTES.md` |
| 装配栈 | 唯一装配点、层顺序、钩子补丁语义 | `harness/stack.py` | `test_harness_stack.py` |
| 投影 | 内核结果 → 平台响应（token 汇总/审批卡/citation/不泄密） | `native_response.py` | `test_agent_native_response.py` |
| 流式 | contextvar sink + astream 透传（无工具轮） | `engine/streaming.py`、`framework/model_adapter.py` | `test_agent_streaming.py` |
| 时间旅行 | `replay_from(checkpoint_id)` + `load_snapshot` | `graph_runtime.py`、`engine/checkpoint.py` | `test_agent_time_travel.py` |

## 3. 多 Agent（Actor 监督树）模块映射

| 模块 | 职责 | 核心文件 | 测试 |
|---|---|---|---|
| Actor 委派 | 子代理包装为 HostTool（委派即工具调用），serial/read_only 并发契约**执行者**（per-spec 锁） | `framework/native_subagents.py`（`adapt_native_subagent`） | `test_agent_native_subagents.py`（含串行不重叠门禁） |
| Actor 实例运行时 | 子代理执行引擎（独立上下文/预算/工具预算/断连收尾） | `subagent.py` | 同上 + legacy 回归 |
| Actor 规格构建 | `SubAgentDefinition` → `NativeSubAgentSpec` → child_runtimes（独立 revision/checkpoint） | `framework/native_subagents.py`、`graph_builder.py` | 同上 |
| 路由预执行 | 单域只读任务直路由子代理（高置信跳过 supervisor） | `workspace_agent/routing_service.py` | 路由测试 |
| 嵌套审批投影 | 子代理挂起 → 父级审批卡（nested_approvals） | `native_response.py` | `test_agent_native_subagents.py` |

## 4. Durable Execution（两 Agent 形态共享的底座）

| 模块 | 职责 | 核心文件 | 测试 |
|---|---|---|---|
| 租约 + fencing | 多实例互斥、epoch 提升、check_owned 每步校验 | `postgres_persistence.py`（`PostgresRunLease`） | 真实 PG 门禁 19 项 |
| 幂等账本 | effect 前后记账、重复 key 拒绝、uncertain 对账 | 同上（`execute_tool`/`reconcile`） | 同上（提交窗口崩溃用例） |
| Outbox 对账 | 提交窗口自动收敛（FR-7） | 同上 + `services/outbox_reconcile_service.py` | `test_outbox_auto_reconciles_after_crash_without_human` |
| 准入队列 | 容量槽 + 排队/超时（背压拒绝） | `postgres_admission_queue.py` | 容量基准 + PG 门禁 |
| 故障演练 | toxiproxy + pg_drill 九场景 | `docker/fault-lab/` | 出口语义对照表 |
| 证据门 | 部署前三证据位 fail-closed | `deploy-v2-remote.sh` | selftest 13 项 |
| 观测 | OTel GenAI 镜像（默认关） | `observability.py` | `test_agent_observability.py` |

## 5. 边界（刻意不在 runtime 内）

| 能力 | 归属 | 依据 |
|---|---|---|
| 图编排/DAG | 工作流引擎（模块 03） | 决策 7：runtime 线性循环是有意决策 |
| 链式 Chain 独立抽象 | 不做（两轨退化形态覆盖） | 决策 7 模式矩阵 |
| handoff / agent 间共享内存 | 不做（演进项需评审） | 多 Agent Actor 架构 §5 |
| 工具轮流式 | provider 层待回传 tool_calls delta | FR-6 已知限制 |
| 24h 长稳 | Locust + 审计已就绪，待测试机窗口 | soak README |
