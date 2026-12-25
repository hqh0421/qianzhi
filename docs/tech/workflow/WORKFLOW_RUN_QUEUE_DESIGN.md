# 工作流运行队列设计注记（V30-WP-03-1）

> 文档版本 1.2｜对应工作包：[V30-WP-03-1](../../product/v3-AgentOS-需求拆解与排期.md)、V30-WP-03-4、V30-WP-03-5、V30-WP-03-6（部分）｜更新时间：2026-12-13｜上级入口：[工作流生产化 PRD](../../prd/modules/03-workflow-production.md)

## 载体选型：PostgreSQL 表 + 租约/fencing

三个候选的裁决：

| 候选 | 结论 | 理由 |
|---|---|---|
| **PostgreSQL 表 + 租约/fencing（选定）** | ✅ | 内核已有同款真实门禁模式（agent 触发域执行租约、准入票据、fencing）——复用成熟语义与既有运维面；queue/lease/claim 全是毫秒级短事务，单 PG 足够；不引入新组件 |
| Celery + 持久结果 | ❌ | Celery 的 broker 语义（at-least-once + visibility timeout）与租约/fencing 语义不齐；重复投递的幂等账要另建，反而多一层 |
| Redis 队列 | ❌ | 持久性不满足「重启不丢在途任务」（WF-V2-P0-11 硬判据） |

**冻结原则**：改造不改变节点输入统一契约（PRD 03 头部）；AC 只绑定行为不绑定载体——若未来替换载体，本表语义（状态机/租约/fencing）即迁移规格。

## 与 workflow_runs 的关系

**1:1、职责分离**：

| 表 | 承载 | 生命周期 |
|---|---|---|
| `workflow_runs` | 执行态（status/steps/trace/审批/checkpoint） | 永久（审计） |
| `workflow_run_queue`（本表） | 调度态（queued/leased/租约/fencing/标志） | 可安全删除重建（调度态可再生） |

- `run_id` 唯一约束 = 幂等入队（同 run 重复入队返回既有行）；
- 队列行不复制执行输入（payload 只存调度附加信息），执行输入仍以 `workflow_runs` 为准——单一事实源；
- `enqueue` 时机：03-2 改造「写 run + 入队后返回」两写并存（同事务更优，03-2 实施时定）。

## 状态机与并发语义

```
queued ──claim──▶ leased ──complete──▶ completed
  ▲                 │   ├──cancel──▶  cancelled
  │                 │   ├──expire───▶  expired
  │                 ├──wait(审批等待，落 wake_at)──▶ queued（租约释放）
  │                 └──pause(安全点)──▶ paused
  ├──pause(未认领直暂停)─────────────▶ │
  ├──expire(等待到期未批准)──────────▶ expired
  └──resume(重入队)◀──────────────────┘
```

- **claim**：`FOR UPDATE SKIP LOCKED` 候选 + CAS 条件更新——两连接并发认领同一 run 只有一方成功（03-1 AC3 真实 PG 验证）；
- **fencing_token**：per run 单调递增（每次 claim = max+1）。worker 在提交终态时携带令牌，repo 层 `fencing 校验失败` 拒绝——令牌被抢占的旧 worker 不得写入（03-4 AC4；拒绝事件记 WARNING 日志，可按 `run=` 检索）；
- **租约过期回收**：`leased` 且 `lease_expires_at < now()` → `requeue_on_lease_expiry`（attempt+1）——03-3 worker 巡检调用；
  - 2026-12-13：过期扫描按批使用 `FOR UPDATE SKIP LOCKED`，续租与回收均在行锁下刷新状态。仅当仍为 leased 且截至时间严格早于当前时间时回收；已续租、已完成、已回收或恰好到期均跳过。日志只统计实际回收数。离线用例见 `test_workflow_run_queue.py`；隔离 Docker PostgreSQL 16 双会话验证已通过：心跳先持锁时扫描跳过、续租有效；回收先持锁时其他扫描跳过，旧心跳不能恢复租约，attempt 只加一次。见 `test_expiry_scan_skips_locked_and_refreshes_stale_lease`；本轮队列真库文件 18 项通过、离线三组 129 项通过，不能据此推断外部写入恰好一次。
- **durable wait**（03-5，审批等待落库释放）：引擎到审批节点不在协程里阻塞——先把 run 行落 `waiting_approval`（checkpoint / approval_*），执行器返回值 `status == "waiting_approval"` 即挂起信号；worker 收到后 `set_wake_at`（fenced leased→queued + wake_at）：租约释放（活动租约数 0），checkpoint 入 `payload["resume"]`，wake_at = run 行 `approval_expires_at`（引擎缺省 15 分钟，与审批端点的过期判定同源）。claim 的候选条件含 `wake_at <= now`——等待未到期不认领，认领即消费唤醒点；
  - **批准**：`POST /runs/{id}/approval` → `clear_wake_at`（行锁 CAS：清 wake_at 立即可认领，`payload["approvedApprovalId"]` 随行，attempt+1，notify `approval_approved`）→ 任一 worker 认领 → `run_workflow(resume_checkpoint=..., approved_approval_id=...)` 命中引擎既有 `approval_granted` 判定，从审批节点续跑至终态；
  - **拒绝**：run 行 failed/rejected（与 inprocess 一致）+ `cancel_wait`（队列行 → cancelled，notify `approval_rejected`）；
  - **到期**：worker tick 到期扫描（`expired_waits` 候选 → `mark_expired`，fenced）+ 认领兜底（到期行先于扫描被认领时不重入引擎，直接收口）——队列行 expired、run 行 expired、审计 `workflow.run_approval_expired`；此后调用批准端点 → 410（不可重试）+ 审计 `workflow.run_approval_denied`；运行正由 worker 收口审批等待（leased 释放窗口）→ 409 稍后重试；
  - **认领兜底**：带未决审批的行被重新认领（到期未扫、释放窗口内 worker 崩溃后的租约回收、等待中暂停后恢复）不重入引擎——未到期按 run 行重建释放，审批前已完成步骤不重跑；
  - **锁序**：全仓「队列行 → run 行」（lifecycle 请求、worker 收口、批准/过期路径一致），无死锁环；inprocess 模式（无队列行）保持既有进程内续跑与惰性过期语义；
- **取消**（03-4）：`request_cancel` 落库——queued 直接终态；leased 置标志，worker watcher（2s 轮询）读到即协作中止，fencing `cancel` + run 行 cancelled（终态只写一次）；
- **paused**（03-4，durable pause）：`request_pause` 落库——queued 行请求即 paused（无 worker 消费）；leased 行置标志，worker 中止执行后在安全点 `pause`（fenced leased→paused）：租约释放（活动租约数 0），续跑基准入 `payload["resume"]`，run 行置 paused；`resume` 仅 paused 可恢复（行锁 + 状态等值 = CAS，并发恢复只一方成功），回 queued（attempt+1、清标志与遗留 wake_at），任一 worker 认领后经 `run_workflow(resume_checkpoint=...)` 走引擎既有 checkpoint 续跑入口；
- **续跑基准格式**：与审批挂起 checkpoint 同构——`{runId, pauseReason, pausedAt, steps（已完成步骤，进行中的一步丢弃）, stepOutputs, variables, activeEdgeIds, errorBranchTaken, totalTokens, startedAt, elapsedMs, nextIndex, workflowId, workflowHash, targetNodeId, workflow（暂停时的流程定义）}`；单一事实源 = 队列 `payload["resume"]`，run 行 `checkpoint` 只落暂停标记（`pauseReason/pausedAt/nextIndex`）；
- **pg_notify**（03-4）：入队/取消/暂停/恢复在写事务内 `pg_notify('workflow_queue_lifecycle', …)`——NOTIFY 是事务性的（commit 后送达、回滚不送达）；worker 用一条独立 asyncpg 连接 LISTEN，收到即唤醒认领循环。通知只是加速：建连失败/断线按指数退避重连并静默降级为纯轮询，watcher 的 2s 轮询始终保留。

## 实施状态

| 项 | 状态 |
|---|---|
| 迁移 0077（表+索引+唯一约束） | ✅ 2026-12-10 |
| 模型 `WorkflowRunQueue` + 状态机常量（含 03-4 `paused`） | ✅ |
| repo `WorkflowRunQueueRepository`（enqueue/claim/renew/cancel/pause/resume/complete/expire/requeue/set_wake_at/巡检/计数/pg_notify） | ✅ |
| AC1 迁移三步（真 PG upgrade→downgrade→upgrade） | ✅ |
| AC2 状态机单测 | ✅ |
| AC3 并发 claim（真 PG 两连接竞抢）+ fencing 单调 | ✅ |
| AC4 租户隔离（跨工作区读写拒绝） | ✅ |
| 03-2 入队解耦与 worker（消费本 repo） | ✅ 骨架 2026-12-10（v3.0.2） |
| 03-4 跨实例 lifecycle：paused + 取消/暂停/恢复 API + pg_notify 即时唤醒 + fencing 显式用例 | ✅ 2026-12-10（无迁移：paused 复用 status 列，基准入 payload JSONB） |
| 03-5 durable approval：审批等待落库释放（wake_at）+ 批准/拒绝 + 到期过期 + 认领兜底 + 三进程重启演练 | ✅ 2026-12-10（无迁移：复用 wake_at 列与 `payload["resume"]`/`["approvedApprovalId"]`；状态机补 queued→expired） |
| 03-6 触发面全量并入 + 回归矩阵/夜跑 | 四入口已在隔离 PostgreSQL 通过提交到终态验证；双 worker 8 小时故障演练、完整发布门禁仍待补 |

## 03-6 首批接入（2026-12-13）

- 定时触发先锁定并重新检查到期记录；到期时间推进、运行记录和队列写入在同一事务提交，失败不消耗本次调度。相同调度时点使用稳定的运行 ID。列表按工作区、工作流和调度来源读取 worker 写回的运行状态，不改写调度历史。
- Agent 内置 `run_workflow` 在 queued 模式只返回排队回执（`runId`、`status: queued`、`completed: false`），不返回虚构的执行结果。超过队列当前输入限制的请求明确拒绝，不执行截断后的输入。默认 inprocess 及其同步结果契约不变。
- 对外 Webhook 与顶层发布型 Workflow-as-Tool 使用服务端选定的发布快照及版本入队。限时内只在执行终态和队列收口均已提交后返回真实输出；待批、暂停或超时只回运行号和状态，不假报完成，不取消或重新提交任务。普通外部 /run、固定助手 /run 与嵌套调用仍同步；worker 恢复调用链，避免嵌套占满队列后互等。接口细节见[流程应用架构](WORKFLOW_AS_TOOL_ARCHITECTURE.md#46-external-api-surface)。
- 离线回归见 `tests/test_workflow_queued_mode.py` 的 `TestQueuedTriggerSurfaces`。覆盖定时和 Agent 内置工具到 worker 终态、调度失败回滚、历史状态投影、Webhook 和发布工具到真实引擎输出，以及待批/超时、不内联重试、嵌套兼容和审计失败处理。隔离 PostgreSQL 16 验证了定时入队的行锁、失败三表回滚和并发争抢。四入口分别走定时触发、Agent 内置工具、使用临时密钥的本地 ASGI Webhook、顶层发布工具，写入四条运行；两个独立 worker 进程各领取两条，四条全部成功，均只执行一次结束节点、无剩余租约，并核对发布快照与草稿隔离、Webhook 审计和定时列表。使用明确指向临时数据库的 `QIANZHI_ALIGNMENT_POSTGRES_DSN` 运行 `evals/upstream_alignment/test_workflow_queue_pg.py`。本测使用合成输入、无外部副作用，不等于双 worker 8 小时故障演练或完整发布门禁。

## 测试锚点

- 状态机/隔离/幂等/暂停恢复/fencing 拒绝日志/durable wait（wake_at 门禁、释放、唤醒、拒绝、到期）：`tests/test_workflow_run_queue.py`（离线）
- worker 消费（取消/暂停两实例传导、续跑不重跑、执行器接线、审批等待释放/续跑/认领兜底/重启演练·离线）与 API 路由（404/409/CSRF、批准端点 410+审计）：`tests/test_workflow_queued_mode.py`（离线）
- 通知监听器（订阅/重连退避/静默降级）与主循环即时唤醒：`tests/test_workflow_queue_notify.py`（离线）
- 真 PG 语义：`evals/upstream_alignment/test_workflow_queue_pg.py`（claim 竞抢/fencing 单调/租约回收/租户隔离 + 03-4：paused 迁移 CAS/两实例取消传导/恢复行锁 CAS/NOTIFY 事务性送达/真实 worker+引擎暂停恢复全链路 + 03-5：durable wait repo 语义与四类通知送达/落库释放→批准→续跑全链路/到期扫描与认领兜底/三进程重启演练——子进程入口 `tests/fixtures/workflow_approval_worker.py`）

- 短故障演练：`test_worker_hard_exit_before_execution_then_recovery` 在隔离 PG16 下通过真实 worker tick 提交租约，并在任何合成节点执行前让进程硬退（退出码 74）；按数据库时钟等待实际租约到期，不直接修改行。第二个 worker 的 tick 回收并重领，旧 fencing token 收尾被拒绝，仅保留一个成功结果及两个节点步骤，第三个 tick 无可领取。此证据只覆盖执行前故障，不证明执行中或外部写入结果不明可重放。后续 8h 独立双 worker 长跑应每小时注入一次故障，记录注入点、run ID/尝试数/回执和终态，对结果不明的外部副作用先核对回执，不盲目补跑；短演练不计算为 8h。

### 03-6 队列稳定性长时探针

从 `backend` 目录使用项目虚拟环境（需已缓存 `postgres:16-alpine`）：

```powershell
.\.venv\Scripts\python.exe -B scripts/stability/workflow_queue_soak.py --smoke
.\.venv\Scripts\python.exe -B scripts/stability/workflow_queue_soak.py --duration-seconds 28800 --fault-every-seconds 3600 --probe-every-seconds 120
```

脚本拒绝继承的应用/对照数据库 DSN 和 Docker 远程端点，创建带随机认证的 PostgreSQL 16 容器，仅映射 IPv4 回环随机端口，结束清理本次容器与匿名卷。每次探针使用唯一 schema，只入队合成 `start → end`，不启动真实 API、工具、外部节点或发送端。在故障探针中，第一进程提交 claim 后、执行前以 74 硬退；用数据库时钟等待实际租约过期，另一进程接管。检查终态唯一、结束节点只执行一次、旧 token 被拒、无残留租约，再用空 tick 检查无可领取任务。

短检按顺序运行一次故障探针与一次无故障探针，不计作 8 小时通过。时长模式在同一个临时容器内按时运行探针，JSON 包含版本、耗时、故障数、run ID、租约等待时间、终态和清理状态。探针使用独立进程 tick，不等价于两个常驻 worker、持续并发压力、执行中断或外部写入对账；完整 03-6 AC2 验收仍待。

### 03-6 直连 HTTP 的结果未知保护

首批仅覆盖显式 queued、当前顶层工作流的直接 API 节点，按配置方法将非 GET / HEAD / OPTIONS 当作可能写入。经过审批后、调用处理器前，以同一工作区、运行号、租约所有者、fencing token 校验未过期租约，短事务提交布尔标记；提交失败或已有暂停/取消意图均不派发。命中后关闭引擎/HTTP 两层重试和自动重定向。租约过期、确认超时、错误或运行中止时，已标记运行宁可多报未知，也不重放；即使外部响应其实已发生或已收到，也不能据此补发。

扫租约时队列和运行记录在同一事务标为 outcome_unknown，通过既有运行查询显示运行 ID 和固定提示，仅供人工在外部系统核对。全流程重试入口拒绝标记过的运行；未知终态既不能恢复也不再认领。没有新外部查询、补偿、自动核销或凭据；标记不记录 URL、请求内容或响应。首次标记后在提交前进程硬退、下游纯步骤失败、审批等待衔接等情形可能保守进入未知，不能把未知解释为已执行或已撤销。

离线 TestQueuedHttpOutcomeUnknown 使用替身响应和 MockTransport，覆盖执行中失租、迟到结果、跨工作区、令牌和失租拒绝、超时去重、正常结果及不跟随重定向。已有镜像隔离 PG16 的 test_guarded_http_expiry_quarantines_rows_atomically 验证真实租约过期后队列和运行原子收口、陈旧租约拒绝及不可再认领。本用例没有执行 HTTP。真实多进程写入崩溃、外部回执、其他类型节点（Agent、tool、邮件、文件、表格、嵌套工作流）、读取方法被不规范服务写入、inprocess/SSE 路径、单独新建运行和混合版本 worker 不在保证范围内；上线需统一升级该队列的 worker。不是 8 小时长跑结果或 exactly-once 保证。
