"""队列生命周期通知监听（V30-WP-03-4，v3.0）：PG LISTEN/NOTIFY 即时唤醒。

repo 在入队/取消/暂停/恢复的事务内 ``pg_notify(NOTIFY_CHANNEL, ...)``；本模块
用一条独立于 SQLAlchemy 连接池的 asyncpg 裸连接 ``LISTEN`` 同一通道，收到通知
即置位唤醒事件——worker 主循环的轮询等待立刻返回（认领延迟从 ≤poll_seconds
降到毫秒级）。

纪律：**通知只是加速，轮询是兜底**。建连失败/断线/库不可用时静默降级为纯
轮询——监听任务不抛异常、不影响 worker 主循环；恢复后按指数退避自动重连。
NOTIFY 是事务性的：通知在 commit 后送达、回滚不送达，所以「收到通知」蕴含
「对应行变更已提交可见」，唤醒后的认领不会读到旧状态。

用法::

    listener = get_queue_notify_listener()          # 模块级惰性单例（每事件循环一个）
    task = asyncio.create_task(listener.run())      # 后台监听（建连在这里发生）
    ...
    await asyncio.wait_for(listener.wait_wake(), timeout=poll_seconds)
    listener.clear_wake()
    ...
    await listener.stop()                           # 幂等；run() 随即退出
"""

from __future__ import annotations

import asyncio
import re
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any

from asyncpg import connect as _asyncpg_connect

from app.config import settings
from app.libs.logging import get_logger
from app.repositories.workflow_run_queue_repository import NOTIFY_CHANNEL

logger = get_logger("worker.queue_notify")


def to_asyncpg_dsn(url: str | None = None) -> str:
    """``settings.database_url``（``postgresql+asyncpg://``）→ asyncpg 的 ``postgresql://``。"""
    value = str(url if url is not None else settings.database_url)
    return re.sub(r"^postgresql\+\w+://", "postgresql://", value)


class QueueNotifyListener:
    """LISTEN 单通道的监听器：connect / subscribe（断线自动重连退避）/ close + 唤醒事件。"""

    def __init__(
        self,
        *,
        dsn: str | None = None,
        channel: str = NOTIFY_CHANNEL,
        connect: Callable[..., Awaitable[Any]] | None = None,
        connect_timeout: float = 5.0,
        backoff_min: float = 1.0,
        backoff_max: float = 30.0,
    ) -> None:
        self._dsn = dsn if dsn is not None else to_asyncpg_dsn()
        self._channel = channel
        self._connect = connect or _asyncpg_connect
        self._connect_timeout = connect_timeout
        self._backoff_min = backoff_min
        self._backoff_max = backoff_max
        self._conn: Any = None
        self._wake = asyncio.Event()
        self._stop = asyncio.Event()
        self._lost = asyncio.Event()
        #: 可观测性：收到的通知条数 / 成功（重）建连次数 / 最近失败摘要 / 最近若干条载荷原文
        self.received = 0
        self.reconnects = 0
        self.last_error = ""
        self.last_payloads: deque[str] = deque(maxlen=32)

    # ------------------------------------------------------------------ 对外

    @property
    def channel(self) -> str:
        return self._channel

    @property
    def connected(self) -> bool:
        conn = self._conn
        if conn is None:
            return False
        try:
            return not conn.is_closed()
        except Exception:
            return False

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    async def wait_wake(self) -> None:
        """等到任一通知（已置位则立即返回）；调用方用 ``wait_for`` 加轮询超时。"""
        await self._wake.wait()

    def clear_wake(self) -> None:
        self._wake.clear()

    async def run(self) -> None:
        """后台任务体：建连 + LISTEN → 等待断线或停止 → 退避重连。

        任何失败只记警告并降级（纯轮询），绝不向调用方抛出；``stop()`` 后退出。
        """
        backoff = self._backoff_min
        while not self._stop.is_set():
            self._lost.clear()
            try:
                conn = await self._connect(dsn=self._dsn, timeout=self._connect_timeout)
                conn.add_termination_listener(self._on_terminated)
                # asyncpg 的 add_listener 自身下发 LISTEN
                await conn.add_listener(self._channel, self._on_notify)
                self._conn = conn
                self.reconnects += 1
                backoff = self._backoff_min
                self.last_error = ""
                logger.info("Queue notify listener subscribed: channel=%s", self._channel)
                if self._stop.is_set():
                    break
                await self._wait_until_stopped_or_lost()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"[:300]
                logger.warning(
                    "Queue notify listener unavailable (polling fallback): %s", self.last_error
                )
            finally:
                await self._close_conn()
            if self._stop.is_set():
                break
            await self._sleep_or_stop(backoff)
            backoff = min(backoff * 2, self._backoff_max)

    async def stop(self) -> None:
        """停止监听（幂等）：置停止位并关闭连接；``run()`` 随即退出。"""
        self._stop.set()
        await self._close_conn()

    # ------------------------------------------------------------------ 回调

    def _on_notify(self, conn: Any, pid: int, channel: str, payload: str) -> None:
        # 只做唤醒：载荷内容由认领查询自己判定，解析失败也不影响唤醒
        self.received += 1
        self.last_payloads.append(payload)
        self._wake.set()

    def _on_terminated(self, conn: Any) -> None:
        self._lost.set()

    # ------------------------------------------------------------------ 内部

    async def _wait_until_stopped_or_lost(self) -> None:
        stop_wait = asyncio.ensure_future(self._stop.wait())
        lost_wait = asyncio.ensure_future(self._lost.wait())
        try:
            await asyncio.wait({stop_wait, lost_wait}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            stop_wait.cancel()
            lost_wait.cancel()
            await asyncio.gather(stop_wait, lost_wait, return_exceptions=True)

    async def _sleep_or_stop(self, delay: float) -> None:
        try:
            await asyncio.wait_for(self._stop.wait(), timeout=delay)
        except TimeoutError:
            pass

    async def _close_conn(self) -> None:
        conn, self._conn = self._conn, None
        if conn is None:
            return
        try:
            await conn.close()
        except Exception:
            try:
                conn.terminate()
            except Exception:
                pass


_singleton: QueueNotifyListener | None = None
_singleton_loop: asyncio.AbstractEventLoop | None = None


def get_queue_notify_listener() -> QueueNotifyListener:
    """模块级惰性单例：每个事件循环一个监听器（worker 进程一条监听连接）。

    只构造不建连——连接在 ``run()`` 里建立，失败只降级不抛。
    """
    global _singleton, _singleton_loop
    loop = asyncio.get_running_loop()
    if _singleton is None or _singleton_loop is not loop or _singleton.stopped:
        _singleton = QueueNotifyListener()
        _singleton_loop = loop
    return _singleton
