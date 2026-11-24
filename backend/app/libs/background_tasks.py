"""后台任务持引工具。

asyncio 只对 Task 持**弱引用**——`asyncio.create_task(coro)` 的返回值无人持有时，
任务可能在任意 await 点被 GC 静默回收（无异常、无日志）。实测重负载场景下，
fire-and-forget 派发的后台检索任务被回收，状态永久停在中间态（检索完成但任务蒸发，
与超时/挂死的全部表象吻合）。凡 fire-and-forget 派发一律走本 helper。
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

logger = logging.getLogger("libs.background_tasks")

_BACKGROUND_TASKS: set[asyncio.Task] = set()


def _log_unobserved(task: asyncio.Task) -> None:
    """fire-and-forget 任务的异常必须留痕（无声失败只会出现在解释器钩子，业务日志全无）。"""
    _BACKGROUND_TASKS.discard(task)
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        logger.error(
            "event=background_task_failed task=%s error=%s",
            task.get_name(),
            str(exc)[:300],
        )


def spawn_background_task(
    coro: Coroutine[Any, Any, Any], *, name: str | None = None
) -> asyncio.Task:
    """创建并持强引用的后台任务（防 GC 静默回收 + 异常留痕）。"""
    task = asyncio.create_task(coro, name=name)
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_log_unobserved)
    return task
