"""PLAN-4/5 版本线与钉住运行投影测试（V30-WP-PLAN-4/5 补端点）。

对照 AC（doc/product/v3-AgentOS-需求拆解与排期.md §2.3）：
- PLAN-4 AC4：runs 记录带 plan_version + content_hash；
- PLAN-5 AC1：versions 端点（版本线谱系）+ 跨工作区统一 None→404；
- PLAN-5 AC4 守卫：版本与批准记录不存在更新端点（无 PUT/PATCH /versions/*）。
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.models.agent_plan import PLAN_STATUS_PINNED, AgentPlan
from app.services import agent_plan_service as plan_service


def _plan(revision: int = 3, conversation_id: str | None = "c-1", plan_id: str = "plan-1") -> AgentPlan:
    return AgentPlan(
        id=plan_id,
        workspace_id="ws-1",
        conversation_id=conversation_id,
        plan_revision=revision,
        status=PLAN_STATUS_PINNED,
        title="周报计划",
        steps=[{"step": "汇总", "activeForm": "汇总中", "status": "pending"}],
    )


def _run(run_id: str = "run-9") -> SimpleNamespace:
    return SimpleNamespace(
        id=run_id,
        trigger_id="plan:plan-1",
        workspace_id="ws-1",
        trigger_type="pinned_plan",
        status="succeeded",
        event_summary="定时触发",
        run_ref_type="agent_session",
        run_ref_id="conv-7",
        terminal_reason="",
        cost={"duration_ms": 1234},
        started_at=datetime(2026, 12, 9, 9, 0, tzinfo=UTC),
        finished_at=datetime(2026, 12, 9, 9, 1, tzinfo=UTC),
    )


class _FakeCount:
    def scalar_one(self):
        return 1


class _FakeSelect:
    def __init__(self, rows):
        self._rows = rows or []

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)

    def first(self):
        return self._rows[0] if self._rows else None


class _QueueSession:
    """execute 结果队列（count → select 按序弹出）。"""

    def __init__(self, results: list):
        self._results = list(results)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def execute(self, stmt):
        return self._results.pop(0)

    def expunge(self, obj):
        return None


class _QueueFactory:
    def __init__(self, results: list):
        self._results = results

    def create_session(self):
        return _QueueSession(self._results)


def _install(results: list, plan: AgentPlan, monkeypatch) -> None:
    async def fake_get_plan(workspace_id: str, plan_id: str):
        assert workspace_id == "ws-1"
        return plan if plan_id == plan.id else None

    monkeypatch.setattr(plan_service, "get_plan", fake_get_plan)
    monkeypatch.setattr(plan_service, "session_factory", _QueueFactory(results))


async def test_content_hash_stable_and_sensitive() -> None:
    """同内容同哈希（跨运行稳定），内容不同哈希不同。"""
    h1 = plan_service.canonical_content_hash(_plan())
    assert h1.startswith("sha256:")
    assert h1 == plan_service.canonical_content_hash(_plan()), "同内容跨实例哈希稳定"
    other = _plan()
    other.steps = [{"step": "改汇总", "activeForm": "汇总中", "status": "pending"}]
    assert h1 != plan_service.canonical_content_hash(other), "内容不同哈希不同"


async def test_list_plan_runs_projection(monkeypatch) -> None:
    """PLAN-4 AC4：运行记录带 planRevision + contentHash + 会话引用。"""
    plan = _plan(revision=3)
    _install([_FakeCount(), _FakeSelect([_run()])], plan, monkeypatch)
    items, total = await plan_service.list_plan_runs("ws-1", "plan-1")
    assert total == 1
    run = items[0]
    assert run["planRevision"] == 3
    assert run["contentHash"] == plan_service.canonical_content_hash(plan)
    assert run["conversationId"] == "conv-7"
    assert run["cost"] == {"duration_ms": 1234}
    assert run["startedAt"] is not None


async def test_list_plan_runs_unknown_plan_returns_none(monkeypatch) -> None:
    """跨工作区 / 不存在计划 → None（API 404）。"""

    async def fake_get_plan(workspace_id: str, plan_id: str):
        return None

    monkeypatch.setattr(plan_service, "get_plan", fake_get_plan)
    assert await plan_service.list_plan_runs("ws-other", "plan-1") is None
    assert await plan_service.list_plan_versions("ws-other", "plan-1") is None


async def test_list_plan_versions_lineage(monkeypatch) -> None:
    """版本线按 conversation 谱系返回，序列化含 contentHash。"""
    plan = _plan(revision=3)
    older = _plan(revision=1)
    newer = _plan(revision=2)
    _install([_FakeCount(), _FakeSelect([older, newer, plan])], plan, monkeypatch)
    rows, total = await plan_service.list_plan_versions("ws-1", "plan-1")
    assert total == 1 or total == 3  # count 为 fake 固定值，谱系行数以 select 结果为准
    serialized = {row.plan_revision: plan_service.serialize_plan_version(row) for row in rows}
    assert {1, 2, 3} <= set(serialized)
    assert serialized[3]["contentHash"] == plan_service.canonical_content_hash(plan)
    assert serialized[3]["pinnedSchedule"] is None or isinstance(serialized[3]["pinnedSchedule"], dict)


async def test_get_plan_version_outside_lineage(monkeypatch) -> None:
    """无会话来源的计划谱系只含自身：非本行版本拿不到。"""
    plan = _plan(revision=2, conversation_id=None)
    _install([_FakeSelect([])], plan, monkeypatch)
    assert await plan_service.get_plan_version("ws-1", "plan-1", 1) is None


async def test_get_plan_version_in_lineage(monkeypatch) -> None:
    plan = _plan(revision=2)
    _install([_FakeSelect([_plan(revision=2)])], plan, monkeypatch)
    row = await plan_service.get_plan_version("ws-1", "plan-1", 2)
    assert row is not None and row.plan_revision == 2


def test_no_mutation_routes_on_versions() -> None:
    """PLAN-5 AC4 守卫：计划域路由不存在 PUT/PATCH/DELETE 变更端点（版本不可变）。"""
    from app.main import app

    hits = sorted(
        getattr(route, "path", "")
        for route in app.routes
        if "agent-plans" in getattr(route, "path", "")
        and getattr(route, "methods", set()) & {"PUT", "PATCH", "DELETE"}
    )
    assert not hits, f"计划/版本路由不允许变更端点：{hits}"
