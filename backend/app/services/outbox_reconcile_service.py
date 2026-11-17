"""Outbox 收敛器（18/FR-7）：提交窗口崩溃后的自动对账闭环。

故障背景：工具「业务效果已提交、账本未记完成」的窗口（进程崩溃/断连）会留下
``UncertainToolExecutionError``，此前只能由人工提供 evidence 对账（真实 PG 门禁
`test_business_commit_before_ledger_crash_requires_reconciliation` 的既有语义）。
FR-7 把其中「效应结果已知」的窗口升级为自动收敛：``PostgresRunLease.execute_tool``
在调用外部 effect 之前写 ``agent_tool_outbox`` pending 行、effect 提交后立即回写
result——崩溃后收敛器凭 outbox 的 result 调既有 ``lease.reconcile`` 落账本，
全程无人工介入。``result`` 为空的 pending 行是「效应未知」窗口，**不**自动收敛
（不能凭空断定无效应），仍走人工对账——at-least-once 口径不变。

调度：API 进程 lifecycle 循环（与 harness_reaper_service 同款模式），周期扫描
``agent_tool_outbox``。租约冲突（原 run 仍活跃）时跳过本轮，下轮再试。
"""

from __future__ import annotations

import asyncio
import json

from app.config import settings
from app.libs.logging import get_logger
from app.services.agent_native_runtime_resources import agent_native_runtime_resources

logger = get_logger("service.outbox_reconcile")


async def reconcile_pending_outbox(persistence) -> dict[str, int]:
    """单轮收敛：扫描 outbox 可自动对账行，逐条取租约 reconcile。

    返回计数：scanned / reconciled / skipped_active（租约被活跃 run 占用）。
    """
    counters = {"scanned": 0, "reconciled": 0, "skipped_active": 0}
    store = persistence.checkpointer
    if store is None:
        return counters
    threads = await persistence.pending_outbox_threads()
    for thread_id in threads:
        try:
            async with persistence.lease(thread_id) as lease:
                rows = await lease.auto_reconcilable_outbox()
                counters["scanned"] += len(rows)
                for row in rows:
                    # 账本口径：reconcile 的 result 必须是 {ok, summary} dict（与
                    # execute_tool 记账形态一致）；outbox 里是 json 文本，解析失败
                    # 的行不自动收敛（留人工，不许硬造形态）。
                    try:
                        payload = json.loads(row["result"])
                    except (TypeError, ValueError):
                        logger.warning(
                            "outbox reconcile skipped non-json result execution=%s", row["execution_key"]
                        )
                        continue
                    valid = (
                        isinstance(payload, dict)
                        and isinstance(payload.get("ok"), bool)
                        and "summary" in payload
                    )
                    if not valid:
                        continue
                    await lease.reconcile(
                        row["execution_key"],
                        actor="outbox-reconciler",
                        evidence=f"outbox auto-reconcile: effect result recorded before ledger completion "
                        f"(tool={row['tool_name']})",
                        result=payload,
                    )
                    await lease.mark_outbox_delivered(row["execution_key"])
                    counters["reconciled"] += 1
        except Exception as exc:  # noqa: BLE001 —— 单线程失败不拖垮整轮
            # 活跃 run 持有租约（RunAlreadyActiveError）等属预期跳过；其余记日志留观。
            counters["skipped_active"] += 1
            logger.warning(
                "outbox reconcile skipped thread=%s reason=%s detail=%s",
                thread_id, type(exc).__name__, str(exc)[:200],
            )
    return counters


async def run_outbox_reconcile_loop() -> None:
    """lifecycle 循环入口：按 settings 周期收敛，直到任务被 cancel（进程退出）。

    曾带 ``stop: asyncio.Event`` 参数但 main.py 以无参启动——生产进程 lifespan
    一到就 TypeError 崩溃（2026-11-18 实测暴露）；改为纯 cancel 语义，与
    harness_reaper_loop 同款。
    """
    interval = max(5, int(getattr(settings, "outbox_reconcile_interval_seconds", 30)))
    while True:
        persistence = agent_native_runtime_resources.persistence
        if persistence is not None and persistence.checkpointer is not None:
            try:
                counters = await reconcile_pending_outbox(persistence)
                if counters["reconciled"]:
                    logger.info("outbox reconcile: %s", counters)
            except Exception:  # noqa: BLE001 —— 周期任务失败等下一轮
                logger.exception("outbox reconcile loop iteration failed")
        await asyncio.sleep(interval)
