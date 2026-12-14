"""计划一等数据结构（AgentOS 阶段一，v3.0）——状态机/审计投影/最小面验收。

收口判据（PRODUCT_DIRECTION §版本域）：计划作为一等数据结构完成。三形态
draft（生成态版本化全保留）/ approved（批准）/ pinned（钉住+调度规格），
审计视图 = 计划版本 × 事件流投影（18/FR-10 v2.0 数据源结论）。
"""

from __future__ import annotations

import pytest

from app.models.agent_plan import (
    PLAN_STATUS_APPROVED,
    PLAN_STATUS_DRAFT,
    PLAN_STATUS_PINNED,
    PLAN_STATUS_RETIRED,
    AgentPlan,
)
from app.services import agent_plan_service as plan_service
from app.services.agent_plan_service import PlanStatusError


class _FakeResult:
    def __init__(self, rows=None, count=None, scalar=None):
        self._rows = rows or []
        self._count = count
        self._scalar = scalar

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)

    def scalar_one(self):
        if self._count is not None:
            return self._count
        if self._scalar is not None:
            return self._scalar
        return self._rows[0] if self._rows else None

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None


class _FakeSession:
    """按 get 主键路由的假会话（服务层状态机验收；PG 投影由门禁覆盖）。"""

    def __init__(self, store: dict):
        self._store = store
        self.added: list = []
        self.max_revision = store.get("max_revision", 0)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        for obj in self.added:
            self._store[(type(obj).__name__, obj.id)] = obj
            if type(obj).__name__ == "AgentPlan":
                self._store["max_revision"] = max(
                    self._store.get("max_revision", 0), obj.plan_revision
                )
        self.added.clear()

    async def refresh(self, obj):
        return None

    async def get(self, model, pk):
        return self._store.get((model.__name__, pk))

    async def execute(self, stmt):
        text = str(stmt).lower()
        if "max(" in text:
            return _FakeResult(scalar=self._store.get("max_revision", 0))
        if "count(" in text:
            return _FakeResult(count=len([k for k in self._store if k[0] == "AgentPlan"]))
        return _FakeResult([v for k, v in self._store.items() if k[0] == "AgentPlan"])

    def expunge(self, obj):
        return None


class _FakeFactory:
    def __init__(self, store: dict):
        self._store = store

    def create_session(self):
        return _FakeSession(self._store)


@pytest.fixture()
def env(monkeypatch):
    store: dict = {}
    monkeypatch.setattr(plan_service, "session_factory", _FakeFactory(store))
    return store


async def test_record_plan_draft_versioned_and_monotonic(env):
    """生成态：draft 落行、revision 单调递增、历史版本全保留（审计需要）。"""
    first = await plan_service.record_plan(
        workspace_id="ws-1",
        conversation_id="c-1",
        thread_id="th-1",
        source_run_id="run-1",
        steps=["调研", "写作", "校对"],
        actor_user_id="u-1",
    )
    assert first.status == PLAN_STATUS_DRAFT
    assert first.plan_revision == 1
    assert [s["content"] for s in first.steps] == ["调研", "写作", "校对"]
    assert first.title == "调研"

    second = await plan_service.record_plan(
        workspace_id="ws-1",
        conversation_id="c-1",
        thread_id="th-1",
        source_run_id="run-2",
        steps=[{"content": "重调研", "activeForm": "调研中"}],
    )
    assert second.plan_revision == 2, "版本单调递增"
    assert first.id != second.id and first.plan_revision == 1, "旧 draft 全保留（不覆盖）"
    assert second.steps[0]["activeForm"] == "调研中"

    # 步数契约：1-8 步
    with pytest.raises(ValueError):
        await plan_service.record_plan(
            workspace_id="ws-1", conversation_id="c-1", thread_id=None,
            source_run_id=None, steps=[],
        )
    with pytest.raises(ValueError):
        await plan_service.record_plan(
            workspace_id="ws-1", conversation_id="c-1", thread_id=None,
            source_run_id=None, steps=[f"步骤{i}" for i in range(9)],
        )


async def test_status_machine_approve_pin_retire(env):
    """状态机即规范：draft→approved→pinned→retired；非法迁移拒绝。"""
    plan = await plan_service.record_plan(
        workspace_id="ws-1", conversation_id="c-1", thread_id=None,
        source_run_id="run-1", steps=["a", "b"],
    )
    env[("AgentPlan", plan.id)] = plan

    approved = await plan_service.approve_plan("ws-1", plan.id, actor_user_id="u-1")
    assert approved.status == PLAN_STATUS_APPROVED

    pinned = await plan_service.pin_plan(
        "ws-1", plan.id, actor_user_id="u-1", schedule={"cron": "0 9 * * 1-5"}
    )
    assert pinned.status == PLAN_STATUS_PINNED
    assert pinned.pinned_schedule == {"cron": "0 9 * * 1-5"}, "钉住保存调度规格"

    retired = await plan_service.retire_plan("ws-1", plan.id, actor_user_id="u-1")
    assert retired.status == PLAN_STATUS_RETIRED

    # 非法迁移：retired 是终态；pinned→approved 不可逆
    with pytest.raises(PlanStatusError):
        await plan_service.approve_plan("ws-1", plan.id)
    draft2 = await plan_service.record_plan(
        workspace_id="ws-1", conversation_id="c-1", thread_id=None,
        source_run_id=None, steps=["x"],
    )
    env[("AgentPlan", draft2.id)] = draft2
    with pytest.raises(PlanStatusError):
        await plan_service.pin_plan("ws-1", draft2.id), "draft 不可直接钉住（必须先批准）"

    # 未知计划 / 越权工作区：404 形态（None）
    assert await plan_service.approve_plan("ws-1", "missing") is None
    assert await plan_service.approve_plan("ws-other", plan.id) is None


async def test_plan_audit_view_projects_events(env, monkeypatch):
    """审计视图 = 计划版本 × 事件流投影（只读）：plan 锚 + 事件序列。"""
    plan = await plan_service.record_plan(
        workspace_id="ws-1", conversation_id="c-9", thread_id="th-9",
        source_run_id="run-9", steps=["一步"],
    )
    env[("AgentPlan", plan.id)] = plan

    class _EventRow:
        id = 12
        run_id = "native-run"
        detail = {"pinned_run_id": "pinned-run"}
        event_type = "tool"
        phase = "completed"
        status = "succeeded"
        name = "web_search"
        created_at = None

    async def _fake_replay(session, *, workspace_id, plan_id, plan_revision, after_id, limit):
        assert (workspace_id, plan_id, plan_revision, after_id, limit) == ("ws-1", plan.id, 1, 5, 2)
        return [_EventRow()], 12, True

    monkeypatch.setattr(plan_service, "replay_pinned_plan_events", _fake_replay)
    view = await plan_service.plan_audit_view("ws-1", plan.id, after_id=5, limit=2)
    assert view["planId"] == plan.id
    assert view["planRevision"] == 1
    assert view["steps"][0]["content"] == "一步"
    assert view["events"][0]["eventType"] == "tool", "事件流投影进审计视图"
    assert view["events"][0]["pinnedRunId"] == "pinned-run"
    assert view["nextCursor"] == 12 and view["hasMore"] is True
    assert await plan_service.plan_audit_view("ws-1", "missing") is None
    assert await plan_service.plan_audit_view("ws-other", plan.id) is None


def test_serialize_plan_shape():
    plan = AgentPlan(
        id="p-1", workspace_id="ws-1", conversation_id="c-1", thread_id=None,
        source_run_id=None, plan_revision=3, status="draft",
        title="t", steps=[{"step": 1, "content": "a"}],
    )
    payload = plan_service.serialize_plan(plan)
    assert payload["id"] == "p-1" and payload["planRevision"] == 3
    assert payload["steps"][0]["content"] == "a"


class TestRuntimeWiring:
    """生成态接线（3b）：native run 收尾把 state.todos 持久化为一等计划行。"""

    async def test_runtime_outcome_records_plan_from_todos(self, monkeypatch):
        from types import SimpleNamespace

        from app.services.workspace_agent import native_runtime_service as nrs

        recorded: list[dict] = []

        async def _fake_record(**kwargs):
            recorded.append(kwargs)
            return SimpleNamespace(id="p-new", plan_revision=1, status="draft")

        monkeypatch.setattr("app.services.agent_plan_service.record_plan", _fake_record)
        result = SimpleNamespace(
            values={
                "todos": [
                    {"content": "调研", "status": "completed"},
                    {"content": "写作", "status": "pending"},
                ]
            },
            thread_id="th-77",
            run_id="run-77",
        )
        await nrs._record_plan_from_state(
            result,
            workspace_id="ws-1",
            conversation_id="c-77",
            actor_user_id="u-1",
        )
        assert len(recorded) == 1
        call = recorded[0]
        assert call["workspace_id"] == "ws-1"
        assert call["conversation_id"] == "c-77"
        assert call["thread_id"] == "th-77" and call["source_run_id"] == "run-77"
        assert call["steps"][0]["content"] == "调研"

    async def test_wiring_failure_never_blocks_main_chain(self, monkeypatch):
        """旁路增强：计划持久化失败只记日志，不抛（会话正确性不依赖它）。"""
        from types import SimpleNamespace

        from app.services.workspace_agent import native_runtime_service as nrs

        async def _boom(**_kwargs):
            raise RuntimeError("db down")

        monkeypatch.setattr("app.services.agent_plan_service.record_plan", _boom)
        result = SimpleNamespace(values={"todos": [{"content": "x", "status": "pending"}]}, thread_id=None, run_id=None)
        await nrs._record_plan_from_state(
            result, workspace_id="ws-1", conversation_id="c-1", actor_user_id=None
        )  # 不抛即通过

    async def test_no_todos_no_plan_row(self, monkeypatch):
        from types import SimpleNamespace

        from app.services.workspace_agent import native_runtime_service as nrs

        recorded: list[dict] = []

        async def _fake_record(**kwargs):
            recorded.append(kwargs)

        monkeypatch.setattr("app.services.agent_plan_service.record_plan", _fake_record)
        await nrs._record_plan_from_state(
            SimpleNamespace(values={"todos": []}, thread_id=None, run_id=None),
            workspace_id="ws-1", conversation_id="c-1", actor_user_id=None,
        )
        assert recorded == [], "无计划不落空行"
