"""Abort/Cancel 生命周期管理（对齐 Sim copilot abort 机制）。

提供对运行中 agent runtime 任务的取消能力：
- AbortManager: 全局注册表，追踪运行中的 asyncio.Task
- AbortSignal: 可传入 runtime 的取消信号（基于 asyncio.Event）
- abort_copilot(): API 调用入口，从外部取消指定会话的任务

Sim 对齐参考：apps/sim/app/api/copilot/chat/abort/route.ts
"""

from __future__ import annotations

import asyncio
import inspect
import time
from collections.abc import Awaitable
from dataclasses import dataclass, field
from typing import Any, TypeVar

from app.libs.logging import get_logger

logger = get_logger("agent.abort")
T = TypeVar("T")
_monotonic = time.monotonic


@dataclass
class AbortSignal:
    """取消信号，可传入 runtime 和 subagent 循环。

    使用 asyncio.Event 实现零开销的取消检测：
    - is_set() 非阻塞检查
    - wait() 可阻塞等待取消（用于超时场景）
    """

    _event: asyncio.Event = field(default_factory=asyncio.Event)
    reason: str = ""
    aborted_at: float = 0.0
    deadline_monotonic: float | None = None

    @property
    def is_aborted(self) -> bool:
        self._expire_deadline_if_needed()
        return self._event.is_set()

    async def wait(self) -> None:
        """Wake an execution owner when cancellation is requested."""
        while not self.is_aborted:
            if self.deadline_monotonic is None:
                await self._event.wait()
                continue
            remaining = self.remaining_seconds
            if remaining is None:
                continue
            if remaining <= 0:
                self.abort("deadline_exceeded")
                continue
            try:
                await asyncio.wait_for(self._event.wait(), timeout=remaining)
            except asyncio.TimeoutError:
                # Timer callbacks can run fractionally before time.monotonic reaches
                # the target on some event loops. Re-check instead of returning early.
                continue

    @property
    def remaining_seconds(self) -> float | None:
        """Monotonic time left for the whole request; never extends on children."""
        if self.deadline_monotonic is None:
            return None
        return max(0.0, self.deadline_monotonic - _monotonic())

    def set_deadline(self, timeout_seconds: float) -> None:
        """Apply a request deadline, retaining an existing earlier deadline."""
        if timeout_seconds <= 0:
            raise ValueError("Agent deadline must be positive")
        candidate = _monotonic() + timeout_seconds
        if self.deadline_monotonic is None or candidate < self.deadline_monotonic:
            self.deadline_monotonic = candidate

    def _expire_deadline_if_needed(self) -> None:
        if (
            not self._event.is_set()
            and self.deadline_monotonic is not None
            and _monotonic() >= self.deadline_monotonic
        ):
            self.abort("deadline_exceeded")

    def abort(self, reason: str = "user_cancelled") -> None:
        """触发取消信号。"""
        if self._event.is_set():
            return
        self.reason = reason
        self.aborted_at = time.time()
        self._event.set()
        logger.info("AbortSignal triggered: reason=%s", reason)

    def check(self, context: str = "") -> None:
        """检查取消信号，如果已取消则抛出 AbortError。

        在 runtime 循环的每个 step 和每个 tool call 前调用。
        """
        if self.is_aborted:
            raise AbortError(reason=self.reason, context=context)


async def await_with_abort(
    awaitable: Awaitable[T],
    signal: AbortSignal | None,
    *,
    context: str,
) -> T:
    """Cancel one blocking boundary when the shared request signal fires."""
    if signal is None:
        return await awaitable
    try:
        signal.check(context)
    except AbortError:
        if inspect.iscoroutine(awaitable):
            awaitable.close()
        raise
    operation = asyncio.ensure_future(awaitable)
    cancellation = asyncio.create_task(signal.wait())
    try:
        done, _ = await asyncio.wait((operation, cancellation), return_when=asyncio.FIRST_COMPLETED)
        if cancellation in done and signal.is_aborted:
            operation.cancel()
            await asyncio.gather(operation, return_exceptions=True)
            raise AbortError(reason=signal.reason, context=context)
        return operation.result()
    finally:
        if not operation.done():
            operation.cancel()
        cancellation.cancel()
        await asyncio.gather(operation, cancellation, return_exceptions=True)


class AbortError(Exception):
    """Agent 运行被取消时抛出的异常。"""

    def __init__(self, reason: str = "cancelled", context: str = ""):
        self.reason = reason
        self.context = context
        super().__init__(f"Agent aborted: {reason}" + (f" ({context})" if context else ""))


@dataclass
class _RunningTask:
    """注册表中一条运行中任务的记录。"""
    task: asyncio.Task
    signal: AbortSignal
    conversation_id: str | None = None
    workflow_id: str | None = None
    started_at: float = field(default_factory=time.time)


class AbortManager:
    """全局任务注册表，追踪和取消运行中的 copilot 任务。

    以 (workflow_id, conversation_id) 为 key 追踪运行中的 asyncio.Task。
    同一 key 只允许一个活跃任务，新任务会覆盖旧任务的注册（但不自动取消旧任务）。
    """

    _instance: AbortManager | None = None
    _registry: dict[str, _RunningTask]

    def __init__(self) -> None:
        self._registry = {}

    @classmethod
    def get_instance(cls) -> AbortManager:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _make_key(self, workflow_id: str | None, conversation_id: str | None) -> str:
        return f"{workflow_id or ''}:{conversation_id or ''}"

    def register(
        self,
        task: asyncio.Task,
        signal: AbortSignal,
        *,
        workflow_id: str | None = None,
        conversation_id: str | None = None,
    ) -> None:
        """注册一个运行中的任务。"""
        key = self._make_key(workflow_id, conversation_id)
        self._registry[key] = _RunningTask(
            task=task,
            signal=signal,
            conversation_id=conversation_id,
            workflow_id=workflow_id,
        )
        logger.debug(
            "AbortManager register: key=%s workflow=%s conversation=%s registrySize=%d",
            key, workflow_id, conversation_id, len(self._registry),
        )

    def unregister(
        self,
        *,
        workflow_id: str | None = None,
        conversation_id: str | None = None,
    ) -> None:
        """注销一个已完成的任务。"""
        key = self._make_key(workflow_id, conversation_id)
        self._registry.pop(key, None)
        logger.debug(
            "AbortManager unregister: key=%s registrySize=%d",
            key, len(self._registry),
        )

    def abort(
        self,
        *,
        workflow_id: str | None = None,
        conversation_id: str | None = None,
        reason: str = "user_cancelled",
    ) -> dict[str, Any]:
        """取消指定会话的运行中任务。

        两阶段取消（对齐 Sim abort route）：
        1. 设置 AbortSignal，让 runtime 循环在下一次检查时优雅退出
        2. 如果 signal 不生效（如卡在 HTTP 请求中），后续可 cancel asyncio.Task
        """
        key = self._make_key(workflow_id, conversation_id)
        entry = self._registry.get(key)

        if not entry:
            # 尝试模糊匹配：只有 workflow_id 或只有 conversation_id
            for k, v in self._registry.items():
                if workflow_id and v.workflow_id == workflow_id:
                    entry = v
                    break
                if conversation_id and v.conversation_id == conversation_id:
                    entry = v
                    break

        if not entry:
            return {"ok": False, "reason": "no_active_task", "key": key}

        entry.signal.abort(reason)
        logger.info(
            "AbortManager abort: key=%s workflow=%s conversation=%s reason=%s elapsedMs=%d",
            key, entry.workflow_id, entry.conversation_id, reason,
            int((time.time() - entry.started_at) * 1000),
        )
        return {
            "ok": True,
            "workflowId": entry.workflow_id,
            "conversationId": entry.conversation_id,
            "elapsedMs": int((time.time() - entry.started_at) * 1000),
        }

    def is_active(
        self,
        *,
        workflow_id: str | None = None,
        conversation_id: str | None = None,
    ) -> bool:
        """检查指定会话是否有运行中的任务。"""
        key = self._make_key(workflow_id, conversation_id)
        entry = self._registry.get(key)
        if not entry:
            return False
        if entry.task.done():
            self._registry.pop(key, None)
            return False
        return True

    def active_count(self) -> int:
        """当前活跃任务数。"""
        # 清理已完成的任务
        done_keys = [k for k, v in self._registry.items() if v.task.done()]
        for k in done_keys:
            self._registry.pop(k, None)
        return len(self._registry)
