"""后台任务持引 helper 的回归测试。

覆盖 asyncio fire-and-forget 的两个真实故障模式：
1. Task 无强引用被 GC 静默回收（任务消失、无异常、无日志）；
2. Task 异常无人 retrieve（只有解释器钩子输出，业务日志无痕）。
"""

from __future__ import annotations

import asyncio
import gc
import logging
from pathlib import Path

from app.libs.background_tasks import _BACKGROUND_TASKS, spawn_background_task

ROOT = Path(__file__).parents[1] / "app"


async def test_spawned_task_survives_gc_without_external_reference() -> None:
    finished = asyncio.Event()

    async def work() -> str:
        await asyncio.sleep(0)
        finished.set()
        return "done"

    task = spawn_background_task(work(), name="gc-survivor")
    assert task in _BACKGROUND_TASKS

    # 丢弃外部引用并强制回收；helper 持有的强引用应保证任务继续运行
    del task
    gc.collect()
    await asyncio.wait_for(finished.wait(), timeout=1)
    # done_callback 在任务完成后下一轮调度执行，再让一个 tick 后断言集合已清理
    await asyncio.sleep(0)
    assert len(_BACKGROUND_TASKS) == 0, "任务完成后必须从持引集合中移除"


async def test_spawned_task_exception_is_logged(caplog) -> None:
    async def broken() -> None:
        raise RuntimeError("boom-from-background")

    task = spawn_background_task(broken(), name="failing-task")
    with caplog.at_level(logging.ERROR, logger="libs.background_tasks"):
        await asyncio.gather(task, return_exceptions=True)
        await asyncio.sleep(0)

    assert any("background_task_failed" in rec.message for rec in caplog.records)
    assert any("boom-from-background" in rec.message for rec in caplog.records)
    assert len(_BACKGROUND_TASKS) == 0


async def test_cancelled_task_does_not_log_error(caplog) -> None:
    started = asyncio.Event()

    async def long_running() -> None:
        started.set()
        await asyncio.sleep(60)

    task = spawn_background_task(long_running(), name="cancelled-task")
    await started.wait()
    task.cancel()
    with caplog.at_level(logging.ERROR, logger="libs.background_tasks"):
        await asyncio.gather(task, return_exceptions=True)
        await asyncio.sleep(0)

    assert not [rec for rec in caplog.records if "background_task_failed" in rec.message]
    assert len(_BACKGROUND_TASKS) == 0


def test_knowledge_reindex_uses_strong_reference_helper() -> None:
    source = (ROOT / "api" / "v1" / "knowledge.py").read_text(encoding="utf-8")
    assert "from app.libs.background_tasks import spawn_background_task" in source
    assert 'spawn_background_task(_do_reindex(), name="kb-reindex")' in source
    assert "asyncio.create_task(_do_reindex())" not in source
