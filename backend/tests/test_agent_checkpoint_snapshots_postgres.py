"""Real PostgreSQL gate for the Phase 2 snapshot store; opt in explicitly.

覆盖 LANGGRAPH_DECOUPLING.md §5 的验收：跨连接恢复（同一 DSN 两个独立连接）、
历史回读（alist 顺序/limit/before）、adelete_thread 清理、schema_version 入库、
未知消息类型 fail-closed、双写回落（自有表缺失时回落上游 saver）。
"""

import asyncio
import os
import unittest
import uuid

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg import AsyncConnection
from psycopg.rows import dict_row

from app.config import settings
from app.core.agent.engine import QianzhiSnapshotStore
from app.core.agent.engine.checkpoint import (
    DualWriteCheckpointStore,
    SnapshotSerializationError,
    serialize_channel_value,
)
from app.services.agent_native_runtime_resources import build_runtime_conninfo


def _run_with_selector(coro):
    """psycopg async 在 Windows 上需要 Selector 事件循环（Proactor 不兼容）。"""
    loop = asyncio.SelectorEventLoop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def _conninfo() -> str:
    return build_runtime_conninfo(settings.database_url).replace("@localhost", "@127.0.0.1")


def _thread_config(thread_id: str, checkpoint_ns: str = "", checkpoint_id: str | None = None):
    configurable = {"thread_id": thread_id, "checkpoint_ns": checkpoint_ns}
    if checkpoint_id:
        configurable["checkpoint_id"] = checkpoint_id
    return {"configurable": configurable}


def _sample_messages() -> list:
    return [
        HumanMessage(content="查证最新版本", id="h-1"),
        AIMessage(
            content="",
            id="a-1",
            tool_calls=[{"id": "call-1", "name": "web_search", "args": {"query": "opik"}}],
        ),
        ToolMessage(content="检索结果", tool_call_id="call-1", name="web_search", id="t-1"),
        AIMessage(content="结论：2.x", id="a-2"),
    ]


@unittest.skipUnless(
    os.getenv("QIANZHI_RUN_INTEGRATION_TESTS") == "1",
    "requires the local integration PostgreSQL database",
)
class SnapshotStorePostgresTests(unittest.TestCase):
    def test_roundtrip_history_delete_and_fail_closed(self) -> None:
        _run_with_selector(self._run_gate())

    async def _run_gate(self) -> None:
        connection = await AsyncConnection.connect(
            _conninfo(),
            autocommit=True,
            prepare_threshold=0,
            row_factory=dict_row,
            options="-c search_path=qianzhi_agent_runtime,pg_catalog",
        )
        try:
            await connection.execute("CREATE SCHEMA IF NOT EXISTS qianzhi_agent_runtime")
            store = QianzhiSnapshotStore(connection)
            await store.setup()
            thread_id = f"snapshot-gate-{uuid.uuid4().hex[:12]}"

            # ── 写入三个快照（两条消息链 + 计数 channel）──
            messages = _sample_messages()
            for step, tail in enumerate(messages, start=1):
                checkpoint_id = f"{step:032d}"
                await store.aput(
                    _thread_config(thread_id),
                    {
                        "v": 4,
                        "id": checkpoint_id,
                        "ts": f"2026-11-13T00:00:0{step}.000000Z",
                        "channel_values": {"messages": messages[:step], "run_steps": step},
                        "channel_versions": {"messages": f"v{step}"},
                        "versions_seen": {"agent": {"messages": f"v{step}"}},
                    },
                    {"source": "loop", "step": step},
                    {},
                )

            # ── 最新回读（跨连接：新开一个连接即跨进程口径）──
            connection_b = await AsyncConnection.connect(
                _conninfo(),
                autocommit=True,
                prepare_threshold=0,
                row_factory=dict_row,
                options="-c search_path=qianzhi_agent_runtime,pg_catalog",
            )
            try:
                store_b = QianzhiSnapshotStore(connection_b)
                latest = await store_b.aget_tuple(_thread_config(thread_id))
                assert latest is not None
                values = latest.checkpoint["channel_values"]
                assert values["messages"] == messages
                assert values["run_steps"] == len(messages)
                assert latest.checkpoint["channel_versions"]["messages"] == f"v{len(messages)}"
                assert latest.metadata["source"] == "loop"

                row = await (
                    await connection_b.execute(
                        "SELECT schema_version FROM agent_graph_snapshots WHERE thread_id = %s LIMIT 1",
                        (thread_id,),
                    )
                ).fetchone()
                assert row["schema_version"] == 1

                # ── pending writes 回读 ──
                await store_b.aput_writes(
                    _thread_config(thread_id, checkpoint_id=latest.checkpoint["id"]),
                    [("messages", AIMessage(content="人工兜底结论", id="a-3"))],
                    task_id="task-w1",
                )
                with_writes = await store_b.aget_tuple(
                    _thread_config(thread_id, checkpoint_id=latest.checkpoint["id"])
                )
                assert with_writes.pending_writes is not None
                # PendingWrite 是 (task_id, channel, value) 三元组（resume 按 w[0]/w[1] 访问）
                write_task_id, write_channel, write_value = with_writes.pending_writes[0]
                assert write_channel == "messages"
                assert write_value.content == "人工兜底结论"
                assert write_task_id == "task-w1"

                # ── 历史回读：最新在前、before 截断、limit 生效 ──
                history = [item async for item in store_b.alist(_thread_config(thread_id))]
                assert len(history) == len(messages)
                assert history[0].checkpoint["id"] > history[-1].checkpoint["id"]
                limited = [item async for item in store_b.alist(_thread_config(thread_id), limit=2)]
                assert len(limited) == 2
                before_first = [
                    item
                    async for item in store_b.alist(
                        _thread_config(thread_id),
                        before=_thread_config(thread_id, checkpoint_id=history[0].checkpoint["id"]),
                    )
                ]
                assert all(item.checkpoint["id"] < history[0].checkpoint["id"] for item in before_first)

                # ── fail-closed：未知消息类型拒绝序列化 ──
                class Exotic(AIMessage):
                    pass

                try:
                    serialize_channel_value([Exotic(content="x", id="e-1")])
                except SnapshotSerializationError:
                    pass
                else:
                    raise AssertionError("unknown message type must fail closed")
            finally:
                await connection_b.close()

            # ── 跨连接删除 ──
            store_delete = QianzhiSnapshotStore(connection)
            await store_delete.adelete_thread(thread_id)
            assert await store_delete.aget_tuple(_thread_config(thread_id)) is None
        finally:
            await connection.close()

    def test_dual_write_roundtrip_and_upstream_fallback(self) -> None:
        _run_with_selector(self._run_dual_gate())

    async def _run_dual_gate(self) -> None:
        thread_id = f"dual-gate-{uuid.uuid4().hex[:12]}"
        connection_a = await AsyncConnection.connect(
            _conninfo(),
            autocommit=True,
            prepare_threshold=0,
            row_factory=dict_row,
            options="-c search_path=qianzhi_agent_runtime,pg_catalog",
        )
        connection_b = await AsyncConnection.connect(
            _conninfo(),
            autocommit=True,
            prepare_threshold=0,
            row_factory=dict_row,
            options="-c search_path=qianzhi_agent_runtime,pg_catalog",
        )
        try:
            await connection_a.execute("CREATE SCHEMA IF NOT EXISTS qianzhi_agent_runtime")
            upstream = AsyncPostgresSaver(connection_a)
            await upstream.setup()
            snapshots = QianzhiSnapshotStore(connection_a)
            await snapshots.setup()
            dual = DualWriteCheckpointStore(upstream, snapshots)

            checkpoint = {
                "v": 4,
                "id": f"{7:032d}",
                "ts": "2026-11-13T00:07:00.000000Z",
                "channel_values": {
                    "messages": [HumanMessage(content="双写冒烟", id="d-h1")],
                    "run_steps": 7,
                },
                "channel_versions": {"messages": "v7"},
                "versions_seen": {},
            }
            await dual.aput(
                _thread_config(thread_id),
                checkpoint,
                {"source": "loop", "step": 7},
                {},
            )

            # 两边都有：双写各落一份
            ours_row = await (
                await connection_a.execute(
                    "SELECT checkpoint_id FROM agent_graph_snapshots WHERE thread_id = %s",
                    (thread_id,),
                )
            ).fetchone()
            assert ours_row is not None
            upstream_row = await (
                await connection_a.execute(
                    "SELECT checkpoint_id FROM checkpoints WHERE thread_id = %s",
                    (thread_id,),
                )
            ).fetchone()
            assert upstream_row is not None

            # 读返回自有快照（内容与写入一致）
            tuple_a = await dual.aget_tuple(_thread_config(thread_id))
            assert tuple_a is not None
            assert tuple_a.checkpoint["channel_values"]["messages"][0].content == "双写冒烟"

            # 回退：自有表行删掉后，读回落上游 saver
            await connection_a.execute(
                "DELETE FROM agent_graph_snapshots WHERE thread_id = %s", (thread_id,)
            )
            store_b = DualWriteCheckpointStore(
                AsyncPostgresSaver(connection_b),
                QianzhiSnapshotStore(connection_b),
            )
            tuple_b = await store_b.aget_tuple(_thread_config(thread_id))
            assert tuple_b is not None
            # 上游 saver 直呼时 messages channel 经 blob 机制不进 channel_values，
            # 只能断言 JSON 原生 channel 的往返。
            assert tuple_b.checkpoint["channel_values"]["run_steps"] == 7

            # 清理
            await connection_a.execute(
                "DELETE FROM checkpoints WHERE thread_id = %s", (thread_id,)
            )
            await connection_a.execute(
                "DELETE FROM checkpoint_blobs WHERE thread_id = %s", (thread_id,)
            )
            await connection_a.execute(
                "DELETE FROM checkpoint_writes WHERE thread_id = %s", (thread_id,)
            )
        finally:
            await connection_a.close()
            await connection_b.close()


if __name__ == "__main__":
    unittest.main()
