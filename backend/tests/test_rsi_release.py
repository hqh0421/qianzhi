"""发布版本单测（FR-13/FR-14）：门禁前置、spec 收口、revision 单调、回滚指针。

重点不是"采纳能成功"，而是"未过门禁的候选无法被采纳"——那是 FR-14 的实质。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.core.agent.rsi.release import (
    RELEASE_ACTIVE,
    RELEASE_ROLLED_BACK,
    RELEASE_SUPERSEDED,
    ReleaseRejectedError,
    assert_can_adopt,
    assert_release_transition,
    next_revision,
    normalize_spec,
    pick_rollback_target,
)
from app.services import harness_release_service as service


class TestAdoptPrecondition:
    def test_eligible_better_passes(self):
        assert_can_adopt(gate_eligible=True, judge_outcome="better")

    def test_eligible_same_passes(self):
        assert_can_adopt(gate_eligible=True, judge_outcome="same")

    def test_blocked_candidate_rejected(self):
        with pytest.raises(ReleaseRejectedError):
            assert_can_adopt(
                gate_eligible=False,
                judge_outcome="better",
                blockers=("critical_case_regressed",),
            )

    def test_worse_rejected_even_if_eligible(self):
        with pytest.raises(ReleaseRejectedError):
            assert_can_adopt(gate_eligible=True, judge_outcome="worse")

    def test_insufficient_rejected(self):
        with pytest.raises(ReleaseRejectedError):
            assert_can_adopt(gate_eligible=True, judge_outcome="insufficient")


class TestNormalizeSpec:
    def test_unknown_fields_dropped(self):
        spec = normalize_spec(
            {"instructions": "新提示词", "evilField": "x", "temperature": 0.1},
            allowed_tools=("search",),
        )
        assert spec.as_dict() == {"instructions": "新提示词"}

    def test_tools_narrowed_to_authorized(self):
        spec = normalize_spec(
            {"toolNames": ["search", "delete_everything"]}, allowed_tools=("search", "fetch")
        )
        assert spec.tool_names == ("search",)

    def test_all_unauthorized_tools_rejected(self):
        with pytest.raises(ReleaseRejectedError):
            normalize_spec({"toolNames": ["rm_rf"]}, allowed_tools=("search",))

    def test_max_steps_out_of_range_rejected(self):
        with pytest.raises(ReleaseRejectedError):
            normalize_spec({"maxSteps": 99}, allowed_tools=("search",))

    def test_invalid_strategy_ignored(self):
        spec = normalize_spec(
            {"instructions": "x" * 10, "executionStrategy": "chaos"}, allowed_tools=()
        )
        assert spec.execution_strategy == ""

    def test_empty_spec_rejected(self):
        with pytest.raises(ReleaseRejectedError):
            normalize_spec({}, allowed_tools=("search",))

    def test_non_dict_rejected(self):
        with pytest.raises(ReleaseRejectedError):
            normalize_spec("instructions", allowed_tools=())


class TestRevision:
    def test_first_revision_is_one(self):
        assert next_revision([]) == 1

    def test_monotonic(self):
        assert next_revision([1, 3, 2]) == 4

    def test_transitions(self):
        assert_release_transition(RELEASE_ACTIVE, RELEASE_SUPERSEDED)
        # 回滚就是把旧版本重新激活：superseded 必须能回到 active
        assert_release_transition(RELEASE_SUPERSEDED, RELEASE_ACTIVE)
        assert_release_transition(RELEASE_ROLLED_BACK, RELEASE_ACTIVE)
        with pytest.raises(ReleaseRejectedError):
            assert_release_transition(RELEASE_ACTIVE, RELEASE_ACTIVE)


class TestRollbackTarget:
    def _release(self, release_id: str, revision: int, status: str):
        return SimpleNamespace(id=release_id, revision=revision, status=status)

    def test_picks_nearest_previous(self):
        current = self._release("r3", 3, RELEASE_ACTIVE)
        releases = [
            current,
            self._release("r2", 2, RELEASE_SUPERSEDED),
            self._release("r1", 1, RELEASE_SUPERSEDED),
        ]
        assert pick_rollback_target(releases, current).id == "r2"

    def test_skips_missing_gap(self):
        """第 2 版被删/不存在时回到第 1 版，而不是报错。"""
        current = self._release("r3", 3, RELEASE_ACTIVE)
        releases = [current, self._release("r1", 1, RELEASE_SUPERSEDED)]
        assert pick_rollback_target(releases, current).id == "r1"

    def test_no_target_returns_none(self):
        current = self._release("r1", 1, RELEASE_ACTIVE)
        assert pick_rollback_target([current], current) is None


class FakeResult:
    def __init__(self, items):
        self._items = items

    def scalars(self):
        return self

    def first(self):
        return self._items[0] if self._items else None

    def all(self):
        return list(self._items)


class FakeSession:
    def __init__(self, answers, workspace=None):
        self._queue = list(answers)
        self.added = []
        self.committed = False
        self.workspace = workspace  # 14/ME-2 生效链测试注入

    async def get(self, model_cls, pk):
        if self.workspace is not None and model_cls.__name__ == "Workspace":
            return self.workspace
        return None

    async def execute(self, stmt):
        item = self._queue.pop(0)
        items = item if isinstance(item, list) else ([] if item is None else [item])
        return FakeResult(items)

    def add(self, item):
        self.added.append(item)

    async def flush(self):
        return None

    async def commit(self):
        self.committed = True


def _experiment():
    return SimpleNamespace(
        id="exp-1",
        workspace_id="ws-1",
        subagent_id="research",
        candidates=[{"candidateId": "cand-a", "specOverride": {"instructions": "改进后的提示词"}}],
    )


def _verdict(eligible: bool, outcome: str, blockers=()):
    return SimpleNamespace(
        candidate_id="cand-a", gate_eligible=eligible, judge_outcome=outcome, blockers=list(blockers)
    )


class TestAdoptService:
    @pytest.mark.asyncio
    async def test_adopt_creates_release_and_supersedes_previous(self):
        previous = SimpleNamespace(id="rel-old", revision=1, status=RELEASE_ACTIVE)
        session = FakeSession([_experiment(), _verdict(True, "better"), [1], previous])
        release = await service.adopt_candidate(
            session,
            workspace_id="ws-1",
            experiment_id="exp-1",
            candidate_id="cand-a",
            actor_id="u-1",
        )
        assert release.revision == 2
        assert release.status == RELEASE_ACTIVE
        assert previous.status == RELEASE_SUPERSEDED
        assert release.spec_override == {"instructions": "改进后的提示词"}
        assert session.committed is True

    @pytest.mark.asyncio
    async def test_blocked_candidate_cannot_be_adopted(self):
        """门禁未放行时，即使请求方声称可以，也必须拒绝。"""
        session = FakeSession([_experiment(), _verdict(False, "better", ["judge_regressed"])])
        with pytest.raises(ReleaseRejectedError):
            await service.adopt_candidate(
                session, workspace_id="ws-1", experiment_id="exp-1", candidate_id="cand-a"
            )
        assert session.added == []

    @pytest.mark.asyncio
    async def test_missing_verdict_rejected(self):
        session = FakeSession([_experiment(), None])
        with pytest.raises(service.ReleaseNotFoundError):
            await service.adopt_candidate(
                session, workspace_id="ws-1", experiment_id="exp-1", candidate_id="cand-a"
            )

    @pytest.mark.asyncio
    async def test_unknown_candidate_spec_rejected(self):
        session = FakeSession([_experiment(), _verdict(True, "better"), [1], None])
        with pytest.raises(service.ReleaseNotFoundError):
            await service.adopt_candidate(
                session, workspace_id="ws-1", experiment_id="exp-1", candidate_id="cand-x"
            )


class TestRollbackService:
    @pytest.mark.asyncio
    async def test_rollback_switches_pointer(self):
        releases = [
            SimpleNamespace(id="r2", revision=2, status=RELEASE_ACTIVE, rolled_back_at=None, rollback_reason=""),
            SimpleNamespace(id="r1", revision=1, status=RELEASE_SUPERSEDED, rolled_back_at=None, rollback_reason=""),
        ]
        session = FakeSession([releases])
        target = await service.rollback(
            session, workspace_id="ws-1", subagent_id="research", reason="线上退化"
        )
        assert target.id == "r1"
        assert target.status == RELEASE_ACTIVE
        assert releases[0].status == RELEASE_ROLLED_BACK

    @pytest.mark.asyncio
    async def test_rollback_without_history_rejected(self):
        releases = [
            SimpleNamespace(id="r1", revision=1, status=RELEASE_ACTIVE, rolled_back_at=None, rollback_reason="")
        ]
        session = FakeSession([releases])
        with pytest.raises(ReleaseRejectedError):
            await service.rollback(session, workspace_id="ws-1", subagent_id="research")

    @pytest.mark.asyncio
    async def test_rollback_to_same_release_rejected(self):
        releases = [
            SimpleNamespace(id="r1", revision=1, status=RELEASE_ACTIVE, rolled_back_at=None, rollback_reason="")
        ]
        session = FakeSession([releases])
        with pytest.raises(ReleaseRejectedError):
            await service.rollback(
                session, workspace_id="ws-1", subagent_id="research", target_release_id="r1"
            )


class TestActiveSpecs:
    @pytest.mark.asyncio
    async def test_only_active_returned(self):
        session = FakeSession(
            [[SimpleNamespace(subagent_id="research", spec_override={"instructions": "x"})]]
        )
        specs = await service.active_specs(session, workspace_id="ws-1")
        assert specs == {"research": {"instructions": "x"}}


class TestModelRolePolicyEffectChain:
    """14/ME-2 生效链验收：采纳同步 / 回滚恢复（agent_model_policy 是 ME-1 的读取源）。"""

    @pytest.mark.asyncio
    async def test_adopt_syncs_model_role_policy_to_workspace(self):
        """采纳带 modelRolePolicy 的候选：workspace.agent_model_policy 写入
        executorModelId——ME-1 的 resolve_role_model 据此为子代理选模型。"""
        experiment = _experiment()
        experiment.candidates = [{
            "candidateId": "cand-a",
            "specOverride": {"modelRolePolicy": {"executor": "model-fast-9"}},
        }]
        previous = SimpleNamespace(id="rel-old", revision=1, status=RELEASE_ACTIVE)
        workspace = SimpleNamespace(agent_model_policy={})
        session = FakeSession([experiment, _verdict(True, "better"), [1], previous],
                              workspace=workspace)

        release = await service.adopt_candidate(
            session, workspace_id="ws-1", experiment_id="exp-1", candidate_id="cand-a"
        )
        assert release.spec_override["modelRolePolicy"] == {"executor": "model-fast-9"}
        assert workspace.agent_model_policy.get("executorModelId") == "model-fast-9"

    @pytest.mark.asyncio
    async def test_rollback_revokes_policy_and_applies_target_policy(self):
        """回滚：被回滚版本的配比角色清除（恢复继承），目标自带配比应用。"""
        current = SimpleNamespace(
            id="r2", revision=2, status=RELEASE_ACTIVE, rolled_back_at=None, rollback_reason="",
            spec_override={"modelRolePolicy": {"executor": "model-fast-9"}},
        )
        target = SimpleNamespace(
            id="r1", revision=1, status=RELEASE_SUPERSEDED, rolled_back_at=None, rollback_reason="",
            spec_override={"modelRolePolicy": {"executor": "model-old-1", "planner": "model-old-2"}},
        )
        workspace = SimpleNamespace(agent_model_policy={"executorModelId": "model-fast-9"})
        session = FakeSession([[current, target]], workspace=workspace)

        rolled = await service.rollback(session, workspace_id="ws-1", subagent_id="research")
        assert rolled.id == "r1"
        # executor：被回滚版本配了 fast → 撤销后应用目标的 old
        assert workspace.agent_model_policy["executorModelId"] == "model-old-1"
        # planner：目标自带配比 → 应用
        assert workspace.agent_model_policy.get("plannerModelId") == "model-old-2"

    @pytest.mark.asyncio
    async def test_rollback_without_policy_clears_adopted_policy(self):
        """回滚目标无配比：被回滚版本的配比角色恢复继承默认（清除）。"""
        current = SimpleNamespace(
            id="r2", revision=2, status=RELEASE_ACTIVE, rolled_back_at=None, rollback_reason="",
            spec_override={"modelRolePolicy": {"executor": "model-fast-9"}},
        )
        target = SimpleNamespace(
            id="r1", revision=1, status=RELEASE_SUPERSEDED, rolled_back_at=None, rollback_reason="",
            spec_override={},
        )
        workspace = SimpleNamespace(agent_model_policy={"executorModelId": "model-fast-9"})
        session = FakeSession([[current, target]], workspace=workspace)

        await service.rollback(session, workspace_id="ws-1", subagent_id="research")
        assert "executorModelId" not in workspace.agent_model_policy, "恢复继承默认"
