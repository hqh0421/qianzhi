"""队列生命周期通知监听 + worker 即时唤醒（V30-WP-03-4，v3.0）——离线验收。

* 监听器（app/workers/queue_notify_listener.py）：LISTEN 订阅、收到通知置唤醒事件、
  断线自动重连（指数退避、封顶）、建连失败静默降级不抛、stop 幂等；
* worker 主循环：收到 pg_notify 即时唤醒认领循环（poll_seconds 不再是延迟上限），
  监听不可用 / 建连失败时退回纯轮询，监听任务异常不传导到主循环。

NOTIFY 的事务性送达（commit 后送达、回滚不送达）与真实通道端到端见
evals/upstream_alignment/test_workflow_queue_pg.py。
"""

from __future__ import annotations

import asyncio
import time

import pytest

from app.config import settings
from app.repositories.workflow_run_queue_repository import NOTIFY_CHANNEL
from app.workers import queue_notify_listener as notify_module
from app.workers import workflow_worker as worker
from app.workers.queue_notify_listener import QueueNotifyListener, get_queue_notify_listener, to_asyncpg_dsn


class _FakeConn:
    """asyncpg 连接的最小替身：LISTEN 回调表 + 终止回调。"""

    def __init__(self):
        self.listeners: dict[str, set] = {}
        self.termination: list = []
        self.closed = False

    async def add_listener(self, channel, callback):
        self.listeners.setdefault(channel, set()).add(callback)

    async def remove_listener(self, channel, callback):
        self.listeners.get(channel, set()).discard(callback)

    def add_termination_listener(self, callback):
        self.termination.append(callback)

    def is_closed(self):
        return self.closed

    async def close(self):
        self.closed = True
        for callback in list(self.termination):
            callback(self)

    def terminate(self):
        self.closed = True

    def drop(self):
        """模拟服务端断连（非本端主动 close）。"""
        self.closed = True
        for callback in list(self.termination):
            callback(self)

    def emit(self, channel: str, payload: str = "{}"):
        for callback in list(self.listeners.get(channel, ())):
            callback(self, 4242, channel, payload)


class _ScriptedConnect:
    """按脚本响应建连：异常 = 建连失败，"hang" = 挂起，其余 = 成功返回新连接。"""

    def __init__(self, script=()):
        self.script = list(script)
        self.attempts = 0
        self.conns: list[_FakeConn] = []

    async def __call__(self, *, dsn, timeout):
        self.attempts += 1
        step = self.script.pop(0) if self.script else "ok"
        if isinstance(step, Exception):
            raise step
        if step == "hang":
            await asyncio.Event().wait()
        conn = step if isinstance(step, _FakeConn) else _FakeConn()
        self.conns.append(conn)
        return conn


class _RecordingListener(QueueNotifyListener):
    """记录每次重连退避时长（验证指数增长与封顶）。"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.delays: list[float] = []

    async def _sleep_or_stop(self, delay: float) -> None:
        self.delays.append(delay)
        await super()._sleep_or_stop(delay)


async def _wait_until(predicate, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "条件在限定时间内未满足"
        await asyncio.sleep(0.005)


def _listener(connect, **kwargs) -> QueueNotifyListener:
    return QueueNotifyListener(dsn="postgresql://u:p@db:5432/qianzhi", connect=connect, **kwargs)


class TestQueueNotifyListener:
    async def test_subscribes_to_repo_channel_and_wakes_on_notify(self):
        connect = _ScriptedConnect()
        listener = _listener(connect)
        task = asyncio.create_task(listener.run())
        try:
            await _wait_until(lambda: listener.connected)
            assert connect.attempts == 1
            assert listener.channel == NOTIFY_CHANNEL and NOTIFY_CHANNEL in connect.conns[0].listeners, (
                "订阅通道 = repo 发通知的通道"
            )
            connect.conns[0].emit(NOTIFY_CHANNEL, '{"event":"enqueue","runId":"r-1"}')
            await asyncio.wait_for(listener.wait_wake(), 1)
            assert listener.received == 1

            listener.clear_wake()
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(listener.wait_wake(), 0.05)
        finally:
            await listener.stop()
            await asyncio.wait_for(task, 1)
        assert connect.conns[0].closed, "stop 关闭监听连接"

    async def test_reconnects_with_backoff_after_connection_loss(self):
        connect = _ScriptedConnect()
        listener = _listener(connect)
        task = asyncio.create_task(listener.run())
        try:
            await _wait_until(lambda: listener.connected)
            first = connect.conns[0]
            first.drop()  # 服务端断连
            await _wait_until(lambda: listener.reconnects >= 2)
            assert listener.connected and connect.conns[-1] is not first
            connect.conns[-1].emit(NOTIFY_CHANNEL)  # 新连接已重新订阅，通知仍能唤醒
            await asyncio.wait_for(listener.wait_wake(), 1)
        finally:
            await listener.stop()
            await asyncio.wait_for(task, 1)

    async def test_connect_failures_back_off_exponentially_with_cap(self):
        connect = _ScriptedConnect([OSError("db down")] * 3)
        listener = _RecordingListener(dsn="postgresql://u:p@db:5432/qianzhi", connect=connect, backoff_min=0.01,
                                      backoff_max=0.04)
        task = asyncio.create_task(listener.run())
        try:
            await _wait_until(lambda: listener.connected)
            assert connect.attempts == 4
            assert listener.delays == [0.01, 0.02, 0.04], "退避 1×→2×→封顶"
            assert listener.reconnects == 1 and listener.last_error == "", "恢复后清错误"
        finally:
            await listener.stop()
            await asyncio.wait_for(task, 1)

    async def test_connect_failure_degrades_silently_and_keeps_retrying(self):
        """通知只是加速：监听任务对建连失败只告警不抛（worker 主循环退回纯轮询）。"""
        connect = _ScriptedConnect([OSError("db down"), ConnectionError("still down")])
        listener = _listener(connect, backoff_min=0.01)
        task = asyncio.create_task(listener.run())
        try:
            await _wait_until(lambda: connect.attempts >= 2)
            assert not listener.connected
            assert "down" in listener.last_error, "最近一次失败原因可见（供运维排查）"
            assert not task.done(), "监听任务不因建连失败退出"
            await _wait_until(lambda: listener.connected)
            assert connect.attempts == 3
        finally:
            await listener.stop()
            await asyncio.wait_for(task, 1)

    async def test_stop_during_backoff_exits_without_waiting(self):
        connect = _ScriptedConnect([OSError("db down")] * 100)
        listener = _listener(connect, backoff_min=30)
        task = asyncio.create_task(listener.run())
        await _wait_until(lambda: connect.attempts >= 1)
        await listener.stop()
        await asyncio.wait_for(task, 1)  # 停止不必等退避计时走完
        assert listener.stopped and not listener.connected

    async def test_stop_is_idempotent_and_survives_broken_close(self):
        broken = _FakeConn()
        close_error = RuntimeError("close failed")

        async def _broken_close():
            raise close_error

        broken.close = _broken_close
        connect = _ScriptedConnect([broken])
        listener = _listener(connect)
        task = asyncio.create_task(listener.run())
        await _wait_until(lambda: listener.connected)
        await listener.stop()
        await listener.stop()
        await asyncio.wait_for(task, 1)
        assert broken.closed, "优雅关闭失败时强制 terminate"

    async def test_cancellation_while_connecting_propagates(self):
        connect = _ScriptedConnect(["hang"])
        listener = _listener(connect)
        task = asyncio.create_task(listener.run())
        await _wait_until(lambda: connect.attempts == 1)
        await listener.stop()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    def test_to_asyncpg_dsn_strips_sqlalchemy_driver(self):
        assert to_asyncpg_dsn("postgresql+asyncpg://u:p%40ss@h:5432/db") == "postgresql://u:p%40ss@h:5432/db"
        assert to_asyncpg_dsn("postgresql://u:p@h/db") == "postgresql://u:p@h/db"

    def test_default_dsn_follows_settings(self, monkeypatch):
        monkeypatch.setattr(settings, "database_url", "postgresql+asyncpg://u:p@127.0.0.1:15433/qianzhi")
        assert QueueNotifyListener()._dsn == "postgresql://u:p@127.0.0.1:15433/qianzhi"

    async def test_singleton_is_one_per_event_loop_and_recreated_after_stop(self):
        first = get_queue_notify_listener()
        assert get_queue_notify_listener() is first
        await first.stop()
        second = get_queue_notify_listener()
        assert second is not first and not second.stopped


class TestWorkerLoopWake:
    """worker 主循环：通知即时唤醒；监听不可用 = 纯轮询（兜底）。"""

    @pytest.fixture()
    def ticks(self, monkeypatch):
        stamps: list[float] = []

        async def _tick() -> int:
            stamps.append(time.monotonic())
            return 0

        monkeypatch.setattr(worker, "run_worker_tick", _tick)
        return stamps

    async def test_notify_wakes_the_claim_loop_immediately(self, ticks, monkeypatch):
        connect = _ScriptedConnect()
        listener = _listener(connect)
        monkeypatch.setattr(worker, "get_queue_notify_listener", lambda: listener)
        loop = asyncio.create_task(worker.workflow_worker_loop(poll_seconds=30))
        try:
            await _wait_until(lambda: len(ticks) >= 1)
            await _wait_until(lambda: listener.connected)
            connect.conns[0].emit(NOTIFY_CHANNEL, '{"event":"resume","runId":"r-1"}')
            await _wait_until(lambda: len(ticks) >= 2, timeout=2)
            assert ticks[1] - ticks[0] < 1.0, "收到通知即时认领，不等 poll_seconds"
        finally:
            loop.cancel()
            await asyncio.gather(loop, return_exceptions=True)
        assert listener.stopped, "主循环退出时关闭监听"

    async def test_loop_polls_when_listener_cannot_be_created(self, ticks, monkeypatch):
        def _boom():
            raise RuntimeError("no database")

        monkeypatch.setattr(worker, "get_queue_notify_listener", _boom)
        loop = asyncio.create_task(worker.workflow_worker_loop(poll_seconds=0.02))
        try:
            await _wait_until(lambda: len(ticks) >= 3, timeout=2)
        finally:
            loop.cancel()
            await asyncio.gather(loop, return_exceptions=True)

    async def test_loop_polls_when_listener_never_connects(self, ticks, monkeypatch):
        """监听建连持续失败（库不可达）：静默降级，主循环按 poll_seconds 纯轮询。"""
        listener = _listener(_ScriptedConnect([OSError("db down")] * 10_000), backoff_min=0.01, backoff_max=0.02)
        monkeypatch.setattr(worker, "get_queue_notify_listener", lambda: listener)
        loop = asyncio.create_task(worker.workflow_worker_loop(poll_seconds=0.02))
        try:
            await _wait_until(lambda: len(ticks) >= 3, timeout=2)
            assert not listener.connected and listener.last_error
        finally:
            loop.cancel()
            await asyncio.gather(loop, return_exceptions=True)
        assert listener.stopped

    async def test_idle_without_listener_is_a_plain_poll_sleep(self):
        started = time.monotonic()
        await worker._idle(0.03, None)
        assert time.monotonic() - started >= 0.03

    def test_channel_is_shared_with_repo(self):
        assert notify_module.NOTIFY_CHANNEL == NOTIFY_CHANNEL == "workflow_queue_lifecycle"
