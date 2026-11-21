"""会话回退的内核联动（02/FR-1）验收。

覆盖：线程最新态指针语义（推进/回拨/再推进/悬空自愈）、rewind fail-closed、
未决审批清理口径（已决保留）、联动服务函数的三种出口（回拨/整线程清空/跳过）、
裁尾端点接线（源扫描）。真实 PG 门禁在 test_agent_checkpoint_snapshots_postgres.py。
"""

import asyncio

from app.core.agent.engine.checkpoint import InMemoryAgentStore, StoredSnapshot
from app.services.workspace_agent import conversation_rewind
from app.services.workspace_agent.conversation_rewind import rewind_kernel_thread


def _snapshot(thread_id: str, checkpoint_id: str, marker: str, created_at: str | None = None) -> StoredSnapshot:
    return StoredSnapshot(
        thread_id=thread_id,
        checkpoint_id=checkpoint_id,
        state={"messages": [], "qianzhi_marker": marker},
        next_step=None,
        step=1,
        created_at=created_at,
    )


def test_pointer_semantics_advance_rewind_and_supersede():
    async def scenario():
        store = InMemoryAgentStore()
        first = await store.save_snapshot("t1", {"messages": []}, next_step=None, step=1)
        second = await store.save_snapshot("t1", {"messages": ["x"]}, next_step=None, step=2)
        assert (await store.load_latest("t1")).checkpoint_id == second

        rewound = await store.rewind_latest_to("t1", first)
        assert rewound.checkpoint_id == first
        assert (await store.load_latest("t1")).checkpoint_id == first
        # 历史行保留：回退可再撤销（回到 second）
        assert any(row.checkpoint_id == second for row in await store.list_snapshots("t1"))

        third = await store.save_snapshot("t1", {"messages": ["x", "y"]}, next_step=None, step=1)
        assert (await store.load_latest("t1")).checkpoint_id == third, "回拨后新快照必须重新接管 latest"

    asyncio.run(scenario())


def test_rewind_latest_to_missing_target_fails_closed():
    async def scenario():
        store = InMemoryAgentStore()
        await store.save_snapshot("t1", {"messages": []}, next_step=None, step=1)
        try:
            await store.rewind_latest_to("t1", "nonexistent")
        except ValueError as exc:
            assert "Rewind target snapshot not found" in str(exc)
        else:
            raise AssertionError("目标快照不存在必须 fail-closed")
        # 失败不得改变 latest
        assert (await store.load_latest("t1")).checkpoint_id is not None

    asyncio.run(scenario())


def test_delete_undecided_approvals_keeps_decided_records():
    async def scenario():
        store = InMemoryAgentStore()
        await store.save_pending_approval("t1", {"call_id": "c1", "tool": "web_search"})
        await store.save_pending_approval("t1", {"call_id": "c2", "tool": "publish"})
        await store.record_decisions("t1", {"c2": {"decision": "approve"}})

        await store.delete_undecided_approvals("t1")

        remaining = await store.load_pending_approvals("t1")
        assert "c1" not in remaining, "未决挂起必须随回退清理（孤儿审批）"
        # 已决行保留：audit 口径（InMemory 由 pending dict 直接承载）
        assert store.pending["t1"]["c2"].get("decision") == "approve"

    asyncio.run(scenario())


class _FakePersistence:
    def __init__(self, store):
        self.checkpointer = store


def test_rewind_kernel_thread_rewinds_to_snapshot_before_cutoff(monkeypatch):
    async def scenario():
        store = InMemoryAgentStore()
        thread_id = conversation_rewind.supervisor_thread_id("ws", "conv", "user-1")
        before = _snapshot(thread_id, "cp-before", "prev-turn", created_at="2026-11-21T09:00:00+00:00")
        after = _snapshot(thread_id, "cp-after", "deleted-turn", created_at="2026-11-21T10:00:00+00:00")
        store.snapshots[thread_id] = [before, after]
        store.latest_pointer[thread_id] = "cp-after"
        await store.save_pending_approval(thread_id, {"call_id": "orphan", "tool": "publish"})
        monkeypatch.setattr(
            conversation_rewind,
            "agent_native_runtime_resources",
            type("R", (), {"persistence": _FakePersistence(store)})(),
        )

        outcome = await rewind_kernel_thread("ws", "conv", "user-1", "2026-11-21T09:30:00+00:00")

        assert outcome["rewound"] is True and outcome["checkpointId"] == "cp-before"
        assert (await store.load_latest(thread_id)).checkpoint_id == "cp-before"
        assert "orphan" not in await store.load_pending_approvals(thread_id)

    asyncio.run(scenario())


def test_rewind_kernel_thread_deletes_thread_when_no_earlier_snapshot(monkeypatch):
    async def scenario():
        store = InMemoryAgentStore()
        thread_id = conversation_rewind.supervisor_thread_id("ws", "conv", "user-1")
        only = _snapshot(thread_id, "cp-only", "first-turn", created_at="2026-11-21T10:00:00+00:00")
        store.snapshots[thread_id] = [only]
        store.latest_pointer[thread_id] = "cp-only"
        monkeypatch.setattr(
            conversation_rewind,
            "agent_native_runtime_resources",
            type("R", (), {"persistence": _FakePersistence(store)})(),
        )

        outcome = await rewind_kernel_thread("ws", "conv", "user-1", "2026-11-21T09:00:00+00:00")

        assert outcome["threadDeleted"] is True and outcome["rewound"] is False
        assert await store.load_latest(thread_id) is None

    asyncio.run(scenario())


def test_rewind_kernel_thread_skips_without_scope(monkeypatch):
    async def scenario():
        monkeypatch.setattr(
            conversation_rewind,
            "agent_native_runtime_resources",
            type("R", (), {"persistence": _FakePersistence(InMemoryAgentStore())})(),
        )
        outcome = await rewind_kernel_thread(None, "conv", "user-1", "2026-11-21T09:00:00+00:00")
        assert outcome["skipped"] == "missing_scope"

    asyncio.run(scenario())


def test_supervisor_thread_id_matches_runtime_digest_inputs():
    """线程 id 与 graph_runtime._config 同构：同名目、同顺序（错一位就回错线程）。"""
    from app.core.agent.framework.host_tools import digest

    expected = digest(["qianzhi-native-runtime-v1", "workspace_supervisor", "ws", "conv", "user-1"])
    assert conversation_rewind.supervisor_thread_id("ws", "conv", "user-1") == expected


def test_truncate_endpoint_wires_kernel_rewind_before_commit():
    """端点必须在消息删除 commit 之前联动内核回拨（源扫描，与授权测试同手法）。"""
    from pathlib import Path

    source_path = Path(__file__).resolve().parents[1] / "app" / "api" / "v1" / "conversation.py"
    source = source_path.read_text(encoding="utf-8")
    assert "rewind_kernel_thread(" in source
    assert source.index("rewind_kernel_thread(") < source.rindex("await session.commit()"), (
        "内核回拨必须先于消息删除的 commit"
    )
    assert "kernelRewound" in source, "审计必须留内核回拨结果"


def test_collect_artifacts_classifies_by_reversibility():
    """产物分级（02/FR-2）：file_write 自动撤销 / 部分可逆留痕 / 工作流走 checkpoint / 外部不可逆。"""
    from app.services.workspace_agent.conversation_rewind import collect_artifacts_from_tool_calls

    calls = [
        {"tool": "web_search", "arguments": {}, "result": {}},
        {"tool": "file_write", "arguments": {"name": "a.md"}, "result": {"data": {"id": "f-1", "name": "a.md"}}},
        {"tool": "file_write", "arguments": {"name": "dup.md"}, "result": {"data": {"id": "f-1", "name": "dup.md"}}},
        {"tool": "file_patch", "arguments": {"file_id": "f-9"}, "result": {}},
        {"tool": "edit_workflow", "arguments": {"workflow_id": "wf-1"}, "result": {}},
        {"tool": "run_browser_task", "arguments": {}, "result": {}},
    ]
    artifacts = collect_artifacts_from_tool_calls(calls)
    assert [f["fileId"] for f in artifacts["files"]] == ["f-1"], "同文件去重"
    assert artifacts["files"][0]["reversible"] is True
    assert [f["fileId"] for f in artifacts["filesPartial"]] == ["f-9"]
    assert artifacts["filesPartial"][0]["reversible"] is False
    assert [w["workflowId"] for w in artifacts["workflows"]] == ["wf-1"]
    assert [i["tool"] for i in artifacts["irreversible"]] == ["run_browser_task"]


def test_collect_artifacts_ignores_readonly_tools():
    from app.services.workspace_agent.conversation_rewind import collect_artifacts_from_tool_calls

    artifacts = collect_artifacts_from_tool_calls(
        [{"tool": "list_workflows", "arguments": {}, "result": {}}, {"tool": "get_workflow", "arguments": {}, "result": {}}]
    )
    assert artifacts == {"files": [], "filesPartial": [], "workflows": [], "irreversible": []}


def test_truncate_endpoint_collects_artifacts_and_exposes_undo():
    """端点接线（源扫描）：产物收集必须在删除前、清单进响应、undo 端点存在。"""
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "app" / "api" / "v1" / "conversation.py").read_text(encoding="utf-8")
    assert source.index("list_assistant_tool_calls_from") < source.index("truncate_from_user_message"), (
        "产物收集必须在裁尾删除之前读行"
    )
    assert '"artifacts": artifacts' in source
    assert "rewind/artifacts/undo" in source
    assert "conversation.rewound_artifacts_undone" in source


def test_edit_workflow_executor_creates_pre_edit_checkpoint():
    """agent 工具链补齐 pre-edit checkpoint（与 copilot 同语义），dry_run 不建。"""
    from pathlib import Path

    source = (
        Path(__file__).resolve().parents[1] / "app" / "core" / "agent" / "tools" / "edit_workflow" / "executor.py"
    ).read_text(encoding="utf-8")
    assert "Before agent edit" in source
    assert source.index("create_checkpoint") < source.rindex("_persist_workflow"), "checkpoint 必须建在持久化之前"
