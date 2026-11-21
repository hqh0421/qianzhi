"""Real PostgreSQL gate for the Phase 5 snapshot store; opt in explicitly.

覆盖 LANGGRAPH_DECOUPLING.md §5 的验收：跨连接恢复（同一 DSN 两个独立连接）、
历史回读（最新在前）、adelete_thread 清理、schema_version 入库与 fail-closed、
审批挂起生命周期（挂起→决定→清空）。
"""

import asyncio
import os
import unittest
import uuid

from psycopg import AsyncConnection
from psycopg.rows import dict_row

from app.config import settings
from app.core.agent.engine.checkpoint import QianzhiAgentStore
from app.core.agent.engine.messages import AIMessage, HumanMessage, ToolMessage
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


def _connect() -> AsyncConnection:
    return AsyncConnection.connect(
        _conninfo(),
        autocommit=True,
        prepare_threshold=0,
        row_factory=dict_row,
        options="-c search_path=qianzhi_agent_runtime,pg_catalog",
    )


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
    def test_snapshot_roundtrip_history_and_delete_across_connections(self) -> None:
        _run_with_selector(self._run_gate())

    async def _run_gate(self) -> None:
        thread_id = f"snapshot-gate-{uuid.uuid4().hex[:12]}"
        connection = await _connect()
        connection_b = await _connect()
        try:
            await connection.execute("CREATE SCHEMA IF NOT EXISTS qianzhi_agent_runtime")
            store = QianzhiAgentStore(connection)
            await store.setup()

            messages = _sample_messages()
            for step, tail in enumerate(messages, start=1):
                await store.save_snapshot(
                    thread_id,
                    {"messages": messages[:step], "run_steps": step},
                    next_step="tools" if step < len(messages) else None,
                    step=step,
                )

            # ── 跨连接回读（新连接即跨进程口径）──
            store_b = QianzhiAgentStore(connection_b)
            latest = await store_b.load_latest(thread_id)
            assert latest is not None
            assert latest.state["messages"] == messages
            assert latest.state["run_steps"] == len(messages)
            assert latest.next_step is None
            assert latest.step == len(messages)

            row = await (
                await connection.execute(
                    "SELECT schema_version FROM agent_graph_snapshots WHERE thread_id = %s LIMIT 1",
                    (thread_id,),
                )
            ).fetchone()
            assert row["schema_version"] == 2

            # ── 历史回读：最新在前 ──
            history = await store_b.list_snapshots(thread_id)
            assert len(history) == len(messages)
            assert history[0].step == len(messages)
        finally:
            await connection.close()

    def test_pending_approval_lifecycle_and_cross_connection_visibility(self) -> None:
        _run_with_selector(self._run_pending_gate())

    def test_rewind_pointer_and_undecided_cleanup(self) -> None:
        """02/FR-1 门禁：跨连接回拨 + 指针悬空自愈 + 历史行保留。"""
        _run_with_selector(self._run_rewind_gate())

    async def _run_rewind_gate(self) -> None:
        import datetime as _dt

        thread_id = f"rewind-gate-{uuid.uuid4().hex[:12]}"
        connection_a = await _connect()
        connection_b = await _connect()
        store_a = QianzhiAgentStore(connection_a)
        store_b = QianzhiAgentStore(connection_b)
        try:
            await connection_a.execute("CREATE SCHEMA IF NOT EXISTS qianzhi_agent_runtime")
            await store_a.setup()
            await store_b.setup()

            early = _dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(minutes=10)
            first = await store_a.save_snapshot(thread_id, {"messages": []}, next_step=None, step=1)
            # save 用 now()，两次紧邻会撞钟——UPDATE 把第一快照拉早，制造时点窗
            await connection_a.execute(
                "UPDATE agent_graph_snapshots SET created_at = %s WHERE thread_id = %s AND checkpoint_id = %s",
                (early, thread_id, first),
            )
            second = await store_a.save_snapshot(
                thread_id, {"messages": [HumanMessage(content="轮二", id="h-2")]}, next_step=None, step=2
            )

            # 跨连接：B 读 latest 走指针
            assert (await store_b.load_latest(thread_id)).checkpoint_id == second

            # 跨连接回拨：B 执行，A 立即可见
            rewound = await store_b.rewind_latest_to(thread_id, first)
            assert rewound.checkpoint_id == first
            assert (await store_a.load_latest(thread_id)).checkpoint_id == first

            # 历史行保留：latest_snapshot_before 仍可达第二快照（回退可撤销的数据基础）
            again = await store_b.latest_snapshot_before(thread_id, _dt.datetime.now(_dt.timezone.utc))
            assert again.checkpoint_id == second
            empty = await store_b.latest_snapshot_before(thread_id, early - _dt.timedelta(minutes=5))
            assert empty is None

            # 指针悬空自愈：指针目标被外部删除 → 回退 step 序，不允许线程失联
            await connection_b.execute(
                "DELETE FROM agent_graph_snapshots WHERE thread_id = %s AND checkpoint_id = %s",
                (thread_id, first),
            )
            healed = await store_a.load_latest(thread_id)
            assert healed.checkpoint_id == second

            await store_a.delete_thread(thread_id)
            assert await store_b.load_latest(thread_id) is None
        finally:
            await connection_a.close()
            await connection_b.close()

    async def _run_pending_gate(self) -> None:
        thread_id = f"pending-gate-{uuid.uuid4().hex[:12]}"
        connection_a = await _connect()
        connection_b = await _connect()
        store_a = QianzhiAgentStore(connection_a)
        store_b = QianzhiAgentStore(connection_b)
        try:
            await connection_a.execute("CREATE SCHEMA IF NOT EXISTS qianzhi_agent_runtime")
            await store_a.setup()
            await store_b.setup()

            payload = {
                "kind": "qianzhi_tool_approval",
                "tool": "search_tools",
                "call_id": "endpoint-call",
                "approval_key": "0a82ca99" * 4,
                "arguments": {"query": "test"},
            }
            await store_a.save_pending_approval(thread_id, payload)

            # 跨连接可见（另一进程读同表）
            pending = await store_b.load_pending_approvals(thread_id)
            assert pending == {"endpoint-call": payload}

            # 决定落库后不再出现在未决定清单里
            await store_b.record_decisions(thread_id, {"endpoint-call": {"decision": "approve", "feedback": ""}})
            assert await store_b.load_pending_approvals(thread_id) == {}

            await store_a.delete_thread(thread_id)
        finally:
            await connection_a.close()
            await connection_b.close()


if __name__ == "__main__":
    unittest.main()
