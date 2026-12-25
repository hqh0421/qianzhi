# 原生 Agent 的 PostgreSQL 持久执行

> 2026-09-11｜状态：Native 已成为 V2 默认平台链；持久 admission ticket 已接入 Runtime，公共排队接口与数据库级故障治理继续推进。
>
> **⚠️ 部分过时（2026-11-17，18/FR-1）**：文中「复用上游 AsyncPostgresSaver」「对应 langgraph-checkpoint-postgres 3.1.2 migrations」的 checkpoint 形态已随 Phase 2/5 换成自有表 `agent_graph_snapshots` + `agent_pending_approvals`（`app/core/agent/engine/checkpoint.py`，运行时 schema 由 `setup()` 幂等自建）；上游 saver 依赖已从 pyproject 摘除。租约/fencing/admission ticket/幂等账本的口径不变。本文待按新内核重写（模块 18 FR-1 后置子项）。

`PostgresAgentPersistence` 复用上游 AsyncPostgresSaver，同时提供跨进程运行互斥、工具执行账本和人工核对记录。图执行使用 `durability="sync"`，在推进下一步前等待检查点提交。宿主业务 session 不再承担原生图检查点的提交职责。

生产部署由 Alembic `20260906_0060` 预建上游 checkpoint 与工具账本，`20260910_0061` 增加运行租约、fencing sequence 和工具账本 token，`20260911_0062` 增加持久 admission ticket、活动 thread 唯一约束和调度索引；结构固定对应 `langgraph-checkpoint-postgres` 3.1.2 的 migrations 0..9。API lifespan 只以 `setup=False` 打开进程级 saver，并验证版本、账本、租约、票据、sequence 和 fencing 列。未升级数据库时启动直接失败，不在请求或启动阶段机会式执行上游 DDL。`setup=True` 仅用于隔离评测和显式初始化。

## 接入和迁移

依赖固定在 backend 的 langchain extra：LangGraph 1.2.11、langgraph-checkpoint-postgres 3.1.2、psycopg 3.3.5；完整制品来源与哈希在 backend/uv.lock。

```python
from app.core.agent.postgres_persistence import PostgresAgentPersistence
from app.core.agent.harness import create_native_agent

storage = PostgresAgentPersistence(
    host_database_dsn,
    schema="qianzhi_agent_runtime",
    max_concurrent_runs=32,
    capacity_wait_seconds=1,
)

# 仅部署迁移阶段显式执行，日常服务启动不自动建表。
async with storage.open(setup=True):
    pass

async with storage.open() as opened:
    agent = create_native_agent(
        definition, model=host_model, tools=host_tools, revision="code-v1",
        checkpointer=opened.checkpointer, persistence=opened,
    )
    result = await agent.run(messages, context=authenticated_context)
```

checkpointer 和 persistence 必须来自同一个已打开的资源对象；仅传入一个外部 checkpointer 不会自动获得账本与跨进程互斥。持久路径拒绝 context.session，防止先记录成功、宿主事务随后回滚；平台式工具通过 context.session_factory 接入：工厂返回每次调用一个独立会话的异步上下文管理器，工具适配器在成功调用返回后提交该会话、失败调用回滚，业务提交先于账本完成记录；未提供工厂时工具收到空会话，需要会话的工具以失败结果返回，不隐藏缺口。失败调用的失败结果本身仍被账本记录。V2 默认 `workspace_agent` 已迁入这条 Native 持久路径；显式 Legacy 回滚继续使用其独立事务实现。schema 只能由宿主配置，名称严格校验，SQL 标识符使用 psycopg Identifier；所有业务参数绑定传递。上游表与新增账本均位于专属 schema，未对旧平台状态表做数据迁移。

连接要求支持 PostgreSQL session 语义，不能把持有会话锁和容量槽的连接放进 transaction-mode 代理池。每个活动运行持有一条专属租约/账本连接，checkpointer 使用另一条连接；等待请求只借用每进程 2 条预热队列短连接，并在进程内串行 claim 事务，不能持有运行租约连接。连接建立设置 5 秒超时。Windows 的 psycopg 异步连接需要 SelectorEventLoop；测试使用 asyncio.Runner 的 loop_factory，应用宿主需明确配置，库不修改全局事件循环。

## 三种状态与恢复行为

| 故障位置 | PostgreSQL 证据 | 恢复行为 |
| --- | --- | --- |
| 工具执行前 | 先持久化 started 记录 | 尚无结果时不盲目重放，进入核对流程 |
| 工具结果已记录，图节点检查点尚未提交 | completed 与完整工具结果 | 复用结果推进图，工具不再执行 |
| 外部副作用已发生，但结果尚未记录 | started，外部结果未知 | 抛出 UncertainToolExecutionError；必须由宿主核对外部事实 |

账本身份由 thread、上游 execution task/namespace 和 tool call ID 组合；另以配置指纹、工具名和最终参数校验一致性。不同图任务重复使用同一个模型 call ID 会产生不同记录，避免错误复用上轮结果。completed 表示工具调用结果已被记录，不保证业务结果一定成功；工具返回的失败结果同样被保留。

## 跨实例所有权与容量准入

每次 Native 运行最终在同一条专属 PostgreSQL 连接上持有两类 session advisory lock：thread 锁保证同一会话只被一个进程推进；容量槽锁把所有 API 实例的活动运行限制在 `AGENT_NATIVE_MAX_CONCURRENT_RUNS`。Runtime 先持久化票据并按公平队首领取，再在有界 handoff 槽中尝试两类锁；容量未就绪便退回票据，等待期间仅轮询短事务。相同 thread 已运行或已有活动票据立即返回 `RunAlreadyActiveError`；最多等待 `AGENT_NATIVE_CAPACITY_WAIT_SECONDS`（默认 1 秒），且全过程监听更早的请求 deadline/取消信号。到期返回携带实际等待毫秒和建议重试秒数的 `AgentCapacityExceededError`，公共响应只暴露安全字段。所有实例必须使用相同配置。

这是一层使用持久票据的有界同步背压，不是用户可见的离线任务队列：内部具备跨实例持久状态和租户公平顺序，但请求超时后会取消票据，尚无公共状态查询、取消或断线继续等待。需要长时间离线执行或优先级调度的任务必须在公共任务协议完成后启用，不能只扩大同步请求等待时间。

## 持久 admission ticket 状态机

`PostgresAdmissionQueue` 已提供独立于运行租约的持久调度原语。票据状态固定为 `queued → claimed → completed`，`queued/claimed` 均可转为 `cancelled` 或在任务 deadline 后转为 `expired`；同一 thread 通过部分唯一索引最多保留一个活动票据。相同 tenant/thread 重试返回原活动票据，不同租户不能读取或复用；票据标识和 claim token 均在 Core 边界验证为 UUID。

`claim_next()` 和 Runtime 使用的 `claim_if_next()` 在短事务中持有数据库级调度 advisory xact lock，先过期任务 deadline、再把已失效但任务仍有效的 claim 退回 `queued`，然后按“当前 claimed 数较少的租户优先；相同负载按创建时间 FIFO”选择下一票据。后者只有在调用方自己的票据确为全局公平队首时才领取，避免请求拿走别人的票。领取产生新的不可伪造 token 和短期 `claim_expires_at`；完成或退回必须同时匹配票据、活动状态、token、claim 时限和任务时限。旧 Worker 的 token 在领取失效后不能完成票据，新 Worker 可重新领取，因此进程重启不会把票据永久卡死。

队列的每个方法只使用短连接/短事务，等待状态不持有运行租约连接。这里的 claim 时限只保护“调度器把票据交给 Worker”这一小段交接，不允许据此抢占正在执行模型或工具的运行租约；真正运行仍以 PostgreSQL session advisory lock 和 fencing token 为所有权真源。

默认 Native Runtime 已通过 `admitted_lease()` 消费该队列。claim 仍有效时才可进入 handoff；取得 thread/容量锁并写入 fencing lease 后完成票据，容量竞争失败则退回，异常/超时/取消则取消活动票据。运行连接只在 claim 获准后建立，票据完成后才交给模型与工具。公共聊天容量满时仍返回 `agent_capacity_exceeded`，前端不展示虚假的排队状态；下一批补用户范围查询/取消、请求断开后继续等待及 Worker 重启端到端门禁。

获得两类锁后，持久层从 PostgreSQL sequence 分配单调递增 fencing token，并把 `thread_id + owner_id + token + slot` 写入 `agent_run_leases`。模型边界、工具执行前、核对操作和最终成功前都检查当前 owner/token；工具完成账本的 UPDATE 同时绑定 token。若另一个所有者已推进 fencing epoch，旧 Worker 得到 `RunLeaseLostError`，不能把本轮投影为成功。连接关闭或进程退出会由 PostgreSQL 自动释放两类锁，后续请求取得新 token；释放时间是审计元数据，不是所有权真源。

`check_owned()` 将 psycopg 连接中断统一映射为 `RunLeaseLostError`。真实门禁通过 `pg_terminate_backend` 主动切断持租约连接，证明旧 Worker 不能继续提交，后续 Worker 可获得更高 token。当前没有基于时间的 TTL 接管：只要数据库仍认为原 session 存活，新实例就不会越过 advisory lock 接管，因此避免两个 Worker 因时钟或心跳延迟同时执行。后续仍需验证数据库服务宕机、真实网络分区和主从切换；若未来允许超时接管，所有外部副作用系统也必须接受 fencing/idempotency key。现有 token 只保护千智数据库租约与工具账本，不能给任意外部 HTTP 服务提供 exactly-once 保证。

## 结果不确定时的闭环

```python
unresolved = await agent.uncertain_tools(context=authenticated_context)

# 宿主查明外部操作已经完成，提供真实结果及证据：
await agent.reconcile_tool(
    unresolved[0]["execution_key"], context=authenticated_context,
    evidence=host_verified_evidence, result=host_verified_tool_result,
)

# 或者宿主已经查明外部操作没有发生，明确允许下一次重试：
await agent.reconcile_tool(
    execution_key, context=authenticated_context,
    evidence=host_verified_no_effect_evidence, confirmed_no_effect=True,
)
```

两个选择互斥，证据不可为空。核对操作在同一 thread 锁下验证绑定的 checkpoint，并在一个事务中写入 actor、证据、选择和结果；再修改该条 started 记录。记录外部结果后复用结果；确认无副作用后允许同一执行身份重试。核对方法只提供给可信宿主，不接受模型自行判断，平台权限路由和核对 UI 尚未接入。库无法自动证明宿主提供的外部证据真实性。

## 真实验证范围

测试使用本机临时 PostgreSQL **17.11**，固定离线模型，并以独立 autocommit 连接向测试副作用表写入数据，确保副作用不与图或账本共享事务。每轮使用随机 qz_align schema，结束后只删除该测试 schema。测试不停止数据库服务，不改业务表。门禁默认在与开发库隔离的专用数据库 `qianzhi_alignment` 运行（默认派生连接首次自动创建；显式 `QIANZHI_ALIGNMENT_POSTGRES_DSN` 覆盖时不创建）：上游 saver setup 的 `CREATE INDEX CONCURRENTLY` 等待同库全部事务，开发库中默认链运行端点全程持有的共享事务曾使本门禁全部超时。

实测覆盖：

本轮真实 PostgreSQL 门禁 `18 passed in 198.70s`；后端全量和静态门禁见[长期进度](../../progress/AGENT_UPSTREAM_ALIGNMENT_PROGRESS.md)。十八项真实验证如下：

1. 真实连接与服务版本读取。
2. 进程 A 暂停审批并退出，进程 B 恢复；仅产生一次副作用，再次恢复被拒绝。
3. 结果写入账本后、图检查点提交前直接退出进程；新进程恢复不重复工具。
4. 独立副作用提交后直接退出进程；重试明确失败且不重复执行；核对外部表后记录证据并完成恢复。
5. 持锁进程被终止后，新进程获得运行权。
6. 同一 thread 重新接管时 fencing token 单调递增；故障注入篡改 token 后旧 owner 及其工具完成记录均被拒绝。
7. 单槽容量被进程 A 占用时进程 B 有界等待后明确拒绝并返回等待/重试提示；终止 A 后槽位自动释放，B 可进入。
8. 数据库主动终止持租约连接时旧 Worker 统一失权；同一 thread 随后以更高 fencing token 恢复。
9. admission ticket 重复入队幂等；Runtime 重复入队冲突；租户公平领取；调用方不能越过公平队首；取消/任务过期；错误与过期 claim token 被拒绝；两个并发领取不重复；旧 Worker claim 失效后新 Worker 可重新领取。
10. 单槽被占用时 Runtime 票据保持等待；释放后完成 claim→thread/容量 lease 交接，票据成为 completed。
11. 两个真实进程竞争批准同一调用，仅一个执行成功，副作用为一次。
12. 相同模型 call ID 出现在新的图任务中，两个真实操作分别执行，不误用缓存结果。
13. 工具开始记录提交后、实际写入前退出进程；核对无副作用后审计放行，最终只执行一次。
14. 拒绝携带共享未提交 session 的持久执行，副作用为零。
15. 平台式工具（只 flush、依赖宿主会话）经 session_factory 独立会话提交，结果对独立连接可见，账本无未决项。
16. 业务事务提交后、账本完成记录前退出进程；重放报不确定错误，核对已提交业务行后恢复，副作用仅一次。
17. 失败工具调用的已刷写行随该调用会话回滚，运行完成且账本记录失败结果，无残留副作用。
18. 持久运行未提供会话工厂时工具收到空会话，以失败结果完成，不产生副作用。

运行（工作目录 backend）：

```powershell
.venv/Scripts/python.exe -m pytest evals/upstream_alignment/test_postgres_persistence.py -q -p no:cacheprovider
```

默认读取本地 backend/.env 的数据库服务器地址，并把库名替换为专用数据库 `qianzhi_alignment`（不存在时自动创建一次）；凭据不输出；可通过 QIANZHI_ALIGNMENT_POSTGRES_DSN 指定完整测试连接，此时不自动创建任何数据库。仅当 host 为 localhost 时，测试显式使用 IPv4 以避免本机未监听的 IPv6 路径等待。连接失败会使门禁失败，不静默跳过或用替身替代。[机器报告](../../../backend/evals/upstream_alignment/postgres-report.json)记录数据库名、服务版本、依赖版本、源码摘要、故障场景和清理状态。

## 固定负载容量基线

`benchmark_agent_capacity.py` 对真实 PostgreSQL 发起硬边界固定突发负载。2026-09-11 handoff 基线使用 PostgreSQL 17.11、2 个容量槽、每轮 8 个并发尝试、5 轮、租约持有 300ms、容量等待 200ms：40 次尝试中 10 次完成、30 次容量拒绝、异常为 0，拒绝率 75%；峰值活动租约为 2；完成吞吐 4.749 次/秒；准入等待 P50/P95 为 101.711/145.338ms；拒绝等待 P50/P95 为 188/203ms；带基准标签的 PostgreSQL 连接从 3 条预热基线升到 6 条峰值，增量 3。完整环境、原始指标、结构门禁与源码哈希见[机器报告](../../../backend/evals/upstream_alignment/capacity-benchmark-report.json)。

该结果证明容量锁严格生效，且等待请求不再按 8 个并发线性增加租约连接；连接增量由最多 2 条活动 lease/handoff 与短暂观测重叠构成。它是单台开发机上的固定突发负载，不是生产 SLA、持续吞吐上限或多实例网络结论。下一步补公共票据查询/取消和多实例持续负载；TTL 接管不能从本报告推出，仍维持 PostgreSQL session 锁为所有权真源。

运行（工作目录 backend，并显式提供隔离数据库 DSN）：

```powershell
.venv/Scripts/python.exe -m evals.benchmark_agent_capacity `
  --dsn $env:QIANZHI_ALIGNMENT_POSTGRES_DSN `
  --output-path evals/upstream_alignment/capacity-benchmark-report.json
```

尚未验证数据库服务整体宕机/主从切换、真实网络分区、外部 HTTP 服务 fencing/幂等、多实例持续吞吐与长稳、公共排队协议、全局成本账本及全平台租户审批接入。故障注入包含终止测试客户端进程、租约行 token 篡改和数据库主动终止单条租约连接，不是终止数据库服务器；固定负载也只是开发机短时基线，不能以本批结果宣布生产稳定性完成。
