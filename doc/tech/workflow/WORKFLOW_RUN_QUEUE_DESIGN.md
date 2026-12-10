# 工作流运行队列设计注记（V30-WP-03-1）

> 文档版本 1.1｜对应工作包：[V30-WP-03-1](../../product/v3-AgentOS-需求拆解与排期.md)、V30-WP-03-4｜更新时间：2026-12-10｜上级入口：[工作流生产化 PRD](../../prd/v2/03-workflow-production.md)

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
  │                 └──pause(安全点)──▶ paused
  ├──pause(未认领直暂停)─────────────▶ │
  └──resume(重入队)◀──────────────────┘
```

- **claim**：`FOR UPDATE SKIP LOCKED` 候选 + CAS 条件更新——两连接并发认领同一 run 只有一方成功（03-1 AC3 真实 PG 验证）；
- **fencing_token**：per run 单调递增（每次 claim = max+1）。worker 在提交终态时携带令牌，repo 层 `fencing 校验失败` 拒绝——令牌被抢占的旧 worker 不得写入（03-4 AC4；拒绝事件记 WARNING 日志，可按 `run=` 检索）；
- **租约过期回收**：`leased` 且 `lease_expires_at < now()` → `requeue_on_lease_expiry`（attempt+1）——03-3 worker 巡检调用；
- **durable wait**：`set_wake_at` 落唤醒点回 queued 释放 worker（03-5 审批等待）；claim 的候选条件含 `wake_at <= now`——未到期不认领；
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
| 03-5 durable approval（节点级 wake_at/event_key） | 待批次 |
| 03-6 触发面全量并入 + 回归矩阵/夜跑 | 待批次 |

## 测试锚点

- 状态机/隔离/幂等/暂停恢复/fencing 拒绝日志：`tests/test_workflow_run_queue.py`（离线）
- worker 消费（取消/暂停两实例传导、续跑不重跑、执行器接线）与 API 路由（404/409/CSRF）：`tests/test_workflow_queued_mode.py`（离线）
- 通知监听器（订阅/重连退避/静默降级）与主循环即时唤醒：`tests/test_workflow_queue_notify.py`（离线）
- 真 PG 语义：`evals/upstream_alignment/test_workflow_queue_pg.py`（claim 竞抢/fencing 单调/租约回收/租户隔离 + 03-4：paused 迁移 CAS/两实例取消传导/恢复行锁 CAS/NOTIFY 事务性送达/真实 worker+引擎暂停恢复全链路）
