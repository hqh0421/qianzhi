"""快照写入故障语义（18/FR-5 软肋①②处置）验收。

对照表登记的三条软肋中①②的可判定收口：
① 裸 OperationalError 无降级映射 → 瞬态分类 + 有界重试 + ``SnapshotWriteUnavailableError``
   细分错误码（run.failed 事件 detail 带 ``error_kind``，运维可区分连接类 vs 数据错误）；
② 无 statement_timeout → psycopg ``options=-c statement_timeout=...`` 会话级注入
   （runtime store + admission queue 双连接构造点）。
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from app.core.agent.engine import InMemoryCheckpointStore
from app.core.agent.engine.snapshot_failures import (
    TRANSIENT_STORE_FAILURE_NAMES,
    SnapshotWriteUnavailableError,
    is_transient_store_failure,
    save_snapshot_resilient,
)


class OperationalError(Exception):
    """类名命中白名单的瞬态异常（引擎层零依赖：不 import psycopg）。"""


class TestTransientClassification:
    """软肋①：瞬态/数据错误分类矩阵。"""

    def test_whitelist_names_are_transient(self):
        assert is_transient_store_failure(OperationalError("conn reset"))
        assert is_transient_store_failure(TimeoutError("timeout"))
        assert is_transient_store_failure(ConnectionError("refused"))

    def test_data_errors_are_not_transient(self):
        assert not is_transient_store_failure(ValueError("bad state"))
        assert not is_transient_store_failure(KeyError("schema"))

    def test_transient_marker_is_honored(self):
        class WeirdError(Exception):
            pass

        exc = WeirdError("custom")
        exc.transient = True
        assert is_transient_store_failure(exc), "显式 transient 标记优先于类名白名单"

    def test_whitelist_covers_psql_error_names(self):
        assert {"OperationalError", "InterfaceError"} <= TRANSIENT_STORE_FAILURE_NAMES


class TestResilientSave:
    """软肋①：瞬态有界重试 + 细分错误码。"""

    def test_transient_recovers_on_retry(self):
        """主从切换类抖动：第一次失败、第二次成功，重试不丢状态。"""
        store = InMemoryCheckpointStore()
        calls = {"n": 0}

        async def flaky_save(thread_id, state, *, next_step, step):
            calls["n"] += 1
            if calls["n"] == 1:
                raise OperationalError("server promoted, reconnect")
            return await store.save_snapshot(thread_id, state, next_step=next_step, step=step)

        checkpoint = asyncio.run(save_snapshot_resilient(
            SimpleNamespace(save_snapshot=flaky_save), "t1", {"m": 1},
            next_step="tools", step=1, base_delay=0.01,
        ))
        assert checkpoint and calls["n"] == 2
        assert (await_latest := asyncio.run(store.load_latest("t1"))) is not None
        assert await_latest.state == {"m": 1}

    def test_transient_exhaustion_raises_typed_error(self):
        """重试耗尽 → SnapshotWriteUnavailableError（细分码），__cause__ 保留原异常。"""
        calls = {"n": 0}

        async def always_down(thread_id, state, *, next_step, step):
            calls["n"] += 1
            raise OperationalError("db down")

        with pytest.raises(SnapshotWriteUnavailableError) as info:
            asyncio.run(save_snapshot_resilient(
                SimpleNamespace(save_snapshot=always_down), "t1", {}, next_step="agent",
                step=1, max_retries=2, base_delay=0.01,
            ))
        assert calls["n"] == 3, "1 首次 + 2 重试"
        assert isinstance(info.value.__cause__, OperationalError)
        assert info.value.kind == "snapshot_unavailable"

    def test_data_error_fails_fast_without_retry(self):
        """数据错误不重试（重试无意义），原样直抛。"""
        calls = {"n": 0}

        async def bad_state(thread_id, state, *, next_step, step):
            calls["n"] += 1
            raise ValueError("invalid state shape")

        with pytest.raises(ValueError):
            asyncio.run(save_snapshot_resilient(
                SimpleNamespace(save_snapshot=bad_state), "t1", {}, next_step="agent",
                step=1, base_delay=0.01,
            ))
        assert calls["n"] == 1, "数据错误零重试"


class TestStatementTimeoutInjection:
    """软肋②：会话级 statement_timeout 注入（两个连接构造点）。"""

    def test_runtime_store_injects_timeout_ms(self):
        from app.core.agent.postgres_persistence import PostgresAgentPersistence as PostgresStore

        store = PostgresStore("postgresql://u:p@h/db", schema="qianzhi_agent_runtime")
        assert "statement_timeout=30000" in store._session_options()
        assert "search_path=qianzhi_agent_runtime" in store._session_options()

    def test_zero_disables_injection(self):
        from app.core.agent.postgres_persistence import PostgresAgentPersistence as PostgresStore

        store = PostgresStore("postgresql://u:p@h/db", statement_timeout_seconds=0)
        assert "statement_timeout" not in store._session_options()

    def test_negative_rejected(self):
        from app.core.agent.postgres_persistence import PostgresAgentPersistence as PostgresStore

        with pytest.raises(ValueError):
            PostgresStore("postgresql://u:p@h/db", statement_timeout_seconds=-1)

    def test_admission_queue_receives_same_timeout(self):
        from app.core.agent.postgres_persistence import PostgresAgentPersistence as PostgresStore

        store = PostgresStore("postgresql://u:p@h/db", statement_timeout_seconds=15)
        assert store.admission_queue.statement_timeout_seconds == 15
        kwargs = store.admission_queue._connection_kwargs()
        assert "statement_timeout=15000" in kwargs["options"]

    def test_admission_queue_negative_rejected(self):
        from app.core.agent.postgres_admission_queue import PostgresAdmissionQueue

        with pytest.raises(ValueError):
            PostgresAdmissionQueue("postgresql://u:p@h/db", statement_timeout_seconds=-5)


class TestFailedEventErrorKind:
    """软肋①出站面：重试耗尽后 run.failed 事件 detail 带 error_kind 细分码。"""

    def test_run_failed_event_carries_snapshot_unavailable_kind(self, monkeypatch):
        """瞬态耗尽 → SnapshotWriteUnavailableError → failed 事件标注细分码。"""
        from pydantic import BaseModel

        from app.core.agent.engine import AIMessage
        from app.core.agent.framework import AgentDefinition, AgentExecutionContext
        from app.core.agent.framework.host_tools import HostInvocation
        from app.core.agent.harness import create_native_agent

        class Empty(BaseModel):
            pass

        class InstantModel:
            """一发收尾，聚焦故障路径本身。"""

            def bind_tools(self, tools, **kwargs):
                return self

            async def ainvoke(self, messages, **kwargs):
                return AIMessage(content="done")

        class DeadStore(InMemoryCheckpointStore):
            """快照写永远瞬态失败（模拟 DB 整体不可用）。"""

            async def save_snapshot(self, thread_id, state, *, next_step, step):
                raise OperationalError("db down")

        captured = []
        original_emit = HostInvocation.emit

        async def spy_emit(self, event_type, phase, status, **kwargs):
            await original_emit(self, event_type, phase, status, **kwargs)
            captured.append((event_type, status, dict(kwargs.get("detail") or {})))

        monkeypatch.setattr(HostInvocation, "emit", spy_emit)

        runtime = create_native_agent(
            AgentDefinition(name="probe", tools=(), max_steps=4),
            model=InstantModel(),
            tools=[],
            checkpointer=DeadStore(),
            revision="snapshot-fail-v1",
        )
        context = AgentExecutionContext(workspace_id="w", conversation_id="c", actor_user_id="u")
        with pytest.raises(SnapshotWriteUnavailableError):
            asyncio.run(runtime.run([{"role": "user", "content": "go"}], context=context))
        failed = [entry for entry in captured if entry[:2] == ("run", "failed")]
        assert failed, "必须发出 run.failed 事件"
        assert failed[-1][2].get("error_kind") == "snapshot_unavailable", (
            "failed 事件必须带细分错误码（不再是无差别的裸失败）"
        )


class TestNativeResourcesBoundedOpen:
    """P5（B1）：runtime 资源 open 有界超时+有限重试——无限挂起变有界失败。"""

    def test_start_gives_up_after_bounded_attempts(self, monkeypatch):
        import asyncio

        from app.services import agent_native_runtime_resources as nrr

        calls = {"n": 0}

        class _SlowPersistence:
            def __init__(self, *args, **kwargs):
                pass

            class _OpenCtx:
                async def __aenter__(self):
                    await asyncio.sleep(999)  # 模拟隧道黑洞（无界等待）

                async def __aexit__(self, *exc):
                    return False

            def open(self, *, setup=False):
                calls["n"] += 1
                return self._OpenCtx()

        monkeypatch.setattr(nrr, "PostgresAgentPersistence", _SlowPersistence)
        monkeypatch.setattr(nrr.settings, "database_url", "postgresql+asyncpg://u:p@h/db", raising=False)
        resources = nrr.AgentNativeRuntimeResources()
        resources.OPEN_TIMEOUT_SECONDS = 0.05
        resources.OPEN_MAX_ATTEMPTS = 3
        resources.OPEN_RETRY_DELAY_SECONDS = 0.01

        async def main():
            started = asyncio.get_event_loop().time()
            with pytest.raises(RuntimeError, match="bounded attempts"):
                await resources.start()
            return asyncio.get_event_loop().time() - started

        elapsed = asyncio.run(main())
        assert calls["n"] == 3, "恰好 3 次有界重试"
        assert elapsed < 5, f"有界失败（实测 {elapsed:.1f}s）——不得无限挂起"
        assert resources._stack is None and resources._persistence is None

    def test_start_succeeds_when_open_returns(self, monkeypatch):
        from app.services import agent_native_runtime_resources as nrr

        class _OkPersistence:
            def __init__(self, *args, **kwargs):
                pass

            class _OpenCtx:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, *exc):
                    return False

            def open(self, *, setup=False):
                return self._OpenCtx()

        opened = {}

        async def _fake_aclose(self):
            opened["closed"] = True

        monkeypatch.setattr(nrr, "PostgresAgentPersistence", _OkPersistence)
        monkeypatch.setattr(nrr.settings, "database_url", "postgresql+asyncpg://u:p@h/db", raising=False)
        resources = nrr.AgentNativeRuntimeResources()
        asyncio.run(resources.start())
        assert resources._persistence is not None
        asyncio.run(resources.stop())
        assert resources._persistence is None
