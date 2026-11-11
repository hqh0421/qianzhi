"""Native 步数预算的穷举测试：分档、软限、停滞、文案。"""

from __future__ import annotations

import pytest

from app.core.agent.harness.budget import (
    TASK_CLASS_EXPECTED_STEPS,
    action_fingerprint,
    budget_exhausted_notice,
    classify_task,
    detect_stagnation,
    plan_step_budget,
    wrap_up_nudge,
)


class TestClassify:
    def test_no_tools_is_single_turn(self):
        assert classify_task(()) == "single_turn"
        assert classify_task(("search",), has_tools=False) == "single_turn"

    def test_browser_wins_over_others(self):
        # 同时具备检索与浏览器能力时按最重的形状算预算，避免中途撞墙。
        assert classify_task(("search", "browser")) == "browser"

    def test_research(self):
        assert classify_task(("web_search", "fetch_url")) == "research"

    def test_code_edit(self):
        assert classify_task(("read_file", "apply_patch")) == "code_edit"

    def test_default_extract(self):
        assert classify_task(("knowledge_search",)) == "extract"

    def test_unknown_tool_name_does_not_raise(self):
        assert classify_task(("some_future_tool",)) == "extract"


class TestPlan:
    def test_never_exceeds_definition_cap(self):
        for task_class in TASK_CLASS_EXPECTED_STEPS:
            budget = plan_step_budget(task_class=task_class, max_steps=8)
            assert budget.total <= 8

    def test_soft_is_below_total(self):
        budget = plan_step_budget(task_class="research", max_steps=20)
        assert budget.soft <= budget.total
        assert budget.soft >= 1

    def test_soft_never_zero_for_tiny_budget(self):
        # 1 步预算下 0.8 取整会得 0，那会让软限一开始就触发。
        budget = plan_step_budget(task_class="extract", max_steps=1)
        assert budget.soft == 1

    def test_undersized_flag(self):
        tight = plan_step_budget(task_class="browser", max_steps=8)
        assert tight.undersized is True
        roomy = plan_step_budget(task_class="extract", max_steps=12)
        assert roomy.undersized is False

    def test_unknown_class_falls_back(self):
        budget = plan_step_budget(task_class="telepathy", max_steps=10)
        assert budget.task_class == "extract"

    def test_zero_max_steps_is_clamped(self):
        budget = plan_step_budget(task_class="extract", max_steps=0)
        assert budget.total == 1


class TestProgress:
    def test_exhausted_only_at_total(self):
        budget = plan_step_budget(task_class="research", max_steps=10)
        assert budget.at(9).exhausted is False
        assert budget.at(10).exhausted is True
        assert budget.at(11).remaining == 0

    def test_wrap_up_before_exhausted(self):
        budget = plan_step_budget(task_class="research", max_steps=10)
        assert budget.at(7).should_wrap_up is False
        assert budget.at(8).should_wrap_up is True
        assert budget.at(8).exhausted is False


class TestFingerprint:
    def test_same_call_same_digest(self):
        assert action_fingerprint("search", {"q": "a", "n": 1}) == action_fingerprint("search", {"n": 1, "q": "a"})

    def test_different_args_differ(self):
        assert action_fingerprint("search", {"q": "a"}) != action_fingerprint("search", {"q": "b"})

    def test_different_tool_differs(self):
        assert action_fingerprint("search", {"q": "a"}) != action_fingerprint("fetch", {"q": "a"})

    def test_unserializable_is_stable(self):
        class Opaque:
            def __repr__(self):
                return "Opaque()"

        assert action_fingerprint("t", {"x": Opaque()}) == action_fingerprint("t", {"x": Opaque()})


class TestStagnation:
    def _seq(self, *names):
        return [action_fingerprint(name, {"i": name}) for name in names]

    def test_empty_and_single_continue(self):
        assert detect_stagnation([]).action == "continue"
        assert detect_stagnation(self._seq("a")).action == "continue"

    def test_pair_nudges(self):
        verdict = detect_stagnation(self._seq("a", "a"))
        assert verdict.kind == "repeat"
        assert verdict.action == "nudge"

    def test_triple_stops(self):
        verdict = detect_stagnation(self._seq("a", "a", "a"))
        assert verdict.action == "stop"

    def test_two_cycle_oscillation(self):
        verdict = detect_stagnation(self._seq("a", "b", "a", "b"))
        assert verdict.kind == "oscillation"
        assert verdict.action == "nudge"

    def test_three_cycle_oscillation(self):
        verdict = detect_stagnation(self._seq("a", "b", "c", "a", "b", "c"))
        assert verdict.kind == "oscillation"

    def test_productive_sequence_continues(self):
        verdict = detect_stagnation(self._seq("a", "b", "c", "d", "e", "f", "g"))
        assert verdict.action == "continue"

    def test_longer_irregular_sequence_continues(self):
        # 只在两个动作间切换但节奏不规则时，不按振荡误停——短环检测必须只在
        # 真正的周期出现时才触发。
        seq = self._seq("a", "b", "b", "a", "b")
        assert detect_stagnation(seq).action in {"continue", "nudge"}

    def test_only_tail_matters(self):
        # 早期重复不该影响当前判断——一旦走出来了就该继续。
        seq = self._seq("a", "a", "a", "b", "c", "d", "e")
        assert detect_stagnation(seq).kind == "none"


class TestCopy:
    def test_wrap_up_mentions_remaining(self):
        budget = plan_step_budget(task_class="extract", max_steps=10)
        text = wrap_up_nudge(budget.at(8))
        assert "剩余 2 步" in text

    def test_undersized_copy_is_blunt(self):
        budget = plan_step_budget(task_class="browser", max_steps=8)
        text = wrap_up_nudge(budget.at(6))
        assert "低于该类任务通常所需" in text

    def test_exhausted_notice_does_not_claim_success(self):
        budget = plan_step_budget(task_class="research", max_steps=10)
        text = budget_exhausted_notice(budget.at(10))
        assert "未完整完成" in text


@pytest.mark.parametrize("task_class", list(TASK_CLASS_EXPECTED_STEPS))
def test_every_task_class_is_plannable(task_class):
    budget = plan_step_budget(task_class=task_class, max_steps=20)
    assert 1 <= budget.soft <= budget.total <= 20
