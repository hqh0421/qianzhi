"""编排行收割器（reaper）：worker 被强杀后的兜底闭环。

FR-18 编排跑在 Celery 任务里，worker OOM/重启/宿主消失会把 optimization 行
永远留在 running（灰度 2026-11-12 实测过 SoftTimeLimitExceeded 后行卡死）——
没有 reaper 时面板一直转圈，且冲突闸（OptimizationConflictError）会拒绝同一
子代理的新一轮发起。API 进程的 lifecycle 循环定期扫描：超过 stale_after
仍未终态的编排/实验行判定为「执行宿主已消失」，落 failed 并把未执行 run 标
skipped。阈值必须大于任务级 Celery 硬限（harness 任务 110 分钟），否则会把
慢任务的正常执行误杀。
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.config import settings
from app.core.agent.rsi.experiment import RUN_QUEUED, RUN_RUNNING, RUN_SKIPPED
from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.models.harness_experiment import HarnessExperiment, HarnessExperimentRun
from app.models.harness_optimization import STATUS_FAILED, STATUS_RUNNING, HarnessOptimization

logger = get_logger("service.harness_reaper")

_EXPERIMENT_ACTIVE_STATUSES = ("pending", "running")
_REAPER_ERROR = "编排超时：执行宿主（worker）已消失，由 reaper 兜底落失败"


async def reap_stale_harness_rows(session, *, now: datetime, stale_after: timedelta) -> dict[str, int]:
    """把超过 stale_after 仍未终态的编排行/实验行落 failed，未执行 run 标 skipped。

    行级落字段 + 单次 commit；调用方负责异常回滚。
    """
    cut = now - stale_after
    stale_optimizations = (
        await session.execute(
            select(HarnessOptimization).where(
                HarnessOptimization.status == STATUS_RUNNING,
                HarnessOptimization.updated_at < cut,
            )
        )
    ).scalars().all()
    for row in stale_optimizations:
        row.status = STATUS_FAILED
        row.error_code = "reaper_timeout"
        row.error_message = _REAPER_ERROR

    stale_experiments = (
        await session.execute(
            select(HarnessExperiment).where(
                HarnessExperiment.status.in_(_EXPERIMENT_ACTIVE_STATUSES),
                HarnessExperiment.updated_at < cut,
            )
        )
    ).scalars().all()
    skipped_runs = 0
    for experiment in stale_experiments:
        experiment.status = "failed"
        experiment.error_message = _REAPER_ERROR
        experiment.finished_at = now
        orphan_runs = (
            await session.execute(
                select(HarnessExperimentRun).where(
                    HarnessExperimentRun.experiment_id == experiment.id,
                    HarnessExperimentRun.status.in_((RUN_QUEUED, RUN_RUNNING)),
                )
            )
        ).scalars().all()
        for run in orphan_runs:
            run.status = RUN_SKIPPED
            run.error_message = _REAPER_ERROR
            skipped_runs += 1

    await session.commit()
    return {
        "optimizations": len(stale_optimizations),
        "experiments": len(stale_experiments),
        "runs": skipped_runs,
    }


async def harness_reaper_loop() -> None:
    """Run bounded reaping using the existing API-process lifecycle scheduler pattern."""
    interval = max(60, settings.harness_reaper_interval_seconds)
    stale_after = timedelta(seconds=settings.harness_reaper_stale_after_seconds)
    while True:
        try:
            summary = await reap_stale_harness_rows(
                session_factory.create_session(),
                now=datetime.now(timezone.utc),
                stale_after=stale_after,
            )
            if summary["optimizations"] or summary["experiments"]:
                logger.info(
                    "Harness reaper reclaimed rows: optimizations=%d experiments=%d runs=%d",
                    summary["optimizations"],
                    summary["experiments"],
                    summary["runs"],
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Harness reaper tick failed")
        await asyncio.sleep(interval)


__all__: list[str] = ["harness_reaper_loop", "reap_stale_harness_rows"]
