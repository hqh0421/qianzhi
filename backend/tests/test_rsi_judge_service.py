"""盲评服务编排单测（FR-9/FR-10）：幂等、降级、门禁、成本归集。

judge 用假调用器注入，不联网。这里验证的是"编排是否按契约办事"，
不验证 judge 本身判得准不准。
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.core.agent.rsi.judgement import OUTCOME_BETTER, OUTCOME_INSUFFICIENT, OUTCOME_WORSE
from app.services import harness_judge_service as service

BASELINE_TEXT = "基线执行：先读取配置文件，再串行执行三步，最后汇总结果并给出结论。"
CANDIDATE_TEXT = "候选执行：先读取配置文件，再并行执行三步，最后汇总结果并给出结论与风险提示。"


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
    """按顺序回答 select，记录 delete/add，不碰真实数据库。"""

    def __init__(self, experiment, runs):
        self._queue = [experiment, runs]
        self.deleted: list[str] = []
        self.added: list = []
        self.committed = False

    async def execute(self, stmt):
        if getattr(stmt, "is_delete", False):
            self.deleted.append(str(stmt))
            return FakeResult([])
        item = self._queue.pop(0)
        items = item if isinstance(item, list) else ([] if item is None else [item])
        return FakeResult(items)

    def add(self, item):
        self.added.append(item)

    def add_all(self, items):
        self.added.extend(items)

    async def commit(self):
        self.committed = True


def _experiment(status="succeeded", candidates=("cand-a",)):
    return SimpleNamespace(
        id="exp-1",
        workspace_id="ws-1",
        status=status,
        used_tokens=0,
        candidates=[{"candidateId": item, "specOverride": {}} for item in candidates],
        task_set=[
            {"caseId": "case-1", "split": "train", "userMessage": "规划一次三步部署", "riskLevel": "low", "tags": []},
            {"caseId": "case-2", "split": "train", "userMessage": "规划一次回滚", "riskLevel": "high", "tags": []},
        ],
    )


def _runs(candidate_ids=("cand-a",), candidate_ok=True, baseline_text=BASELINE_TEXT, candidate_text=CANDIDATE_TEXT):
    runs = []
    for case_id in ("case-1", "case-2"):
        runs.append(
            SimpleNamespace(
                variant="baseline",
                case_id=case_id,
                status="succeeded",
                output_excerpt=baseline_text,
                total_tokens=100,
            )
        )
        for candidate_id in candidate_ids:
            runs.append(
                SimpleNamespace(
                    variant=candidate_id,
                    case_id=case_id,
                    status="succeeded" if candidate_ok else "failed",
                    output_excerpt=candidate_text,
                    total_tokens=120,
                )
            )
    return runs


def _model():
    return SimpleNamespace(id="model-1", provider_id="deepseek", model="judge-model", api_key="sk-x")


def _prefer_candidate_caller(expected: str = "candidate"):
    """模拟一个"总能认出候选更好"的 judge：按内容判断，不受槽位影响。"""
    state = {"calls": 0}

    async def _call(messages):
        state["calls"] += 1
        payload = json.loads(messages[1]["content"])
        candidate_in_a = "并行" in payload["A"]["output"]
        winner = "A" if candidate_in_a else "B"
        if expected != "candidate":
            winner = "B" if candidate_in_a else "A"
        return (
            json.dumps(
                {
                    "winner": winner,
                    "confidence": 0.9,
                    "evidence": [
                    {
                        "quote": "并行执行三步，最后汇总结果"
                        if expected == "candidate"
                        else "串行执行三步，最后汇总结果"
                    }
                ],
                    "reason": "更贴合任务目标",
                }
            ),
            30,
        )

    return _call


async def _run(session, caller, **kwargs):
    return await service.judge_experiment(
        session,
        workspace_id="ws-1",
        experiment_id="exp-1",
        judge_model=_model(),
        judge_caller=caller,
        **kwargs,
    )


class TestPreconditions:
    @pytest.mark.asyncio
    async def test_unfinished_experiment_rejected(self):
        session = FakeSession(_experiment(status="running"), _runs())
        with pytest.raises(service.JudgeNotReadyError):
            await _run(session, _prefer_candidate_caller())

    @pytest.mark.asyncio
    async def test_no_comparable_pair_rejected(self):
        session = FakeSession(_experiment(), _runs(candidate_ok=False))
        with pytest.raises(service.JudgeNotReadyError):
            await _run(session, _prefer_candidate_caller())

    @pytest.mark.asyncio
    async def test_missing_experiment_raises(self):
        session = FakeSession(None, [])
        with pytest.raises(LookupError):
            await _run(session, _prefer_candidate_caller())


class TestJudgementFlow:
    @pytest.mark.asyncio
    async def test_candidate_better_is_eligible_and_persisted(self):
        session = FakeSession(_experiment(), _runs())
        report = await _run(session, _prefer_candidate_caller())

        assert report.recommendation == OUTCOME_BETTER
        assert report.verdicts[0].outcome == OUTCOME_BETTER
        assert report.gates[0].eligible is True
        assert report.judged_pairs == 2
        assert report.judge_tokens == 2 * 2 * 30  # 2 对 × 2 轮 × 30 token

        verdict_rows = [item for item in session.added if type(item).__name__ == "HarnessExperimentVerdict"]
        assert len(verdict_rows) == 1
        assert verdict_rows[0].gate_eligible is True
        assert session.committed is True
        assert session.deleted, "重跑前必须清旧结果"

    @pytest.mark.asyncio
    async def test_worse_candidate_blocked(self):
        session = FakeSession(_experiment(), _runs())
        report = await _run(session, _prefer_candidate_caller(expected="baseline"))
        assert report.verdicts[0].outcome == OUTCOME_WORSE
        assert report.gates[0].eligible is False
        assert "judge_regressed" in report.gates[0].blockers

    @pytest.mark.asyncio
    async def test_judge_tokens_charged_to_experiment(self):
        experiment = _experiment()
        session = FakeSession(experiment, _runs())
        await _run(session, _prefer_candidate_caller())
        assert experiment.used_tokens == 120


class TestDegradation:
    @pytest.mark.asyncio
    async def test_single_pair_failure_does_not_abort(self):
        """一对失败不该让整批白跑，但结论会降级。"""
        state = {"calls": 0}

        async def _flaky(messages):
            state["calls"] += 1
            if state["calls"] == 1:  # 第一对第一轮就崩
                raise RuntimeError("judge 超时")
            payload = json.loads(messages[1]["content"])
            candidate_in_a = "并行" in payload["A"]["output"]
            return json.dumps({"winner": "A" if candidate_in_a else "B", "confidence": 0.9}), 10

        session = FakeSession(_experiment(), _runs())
        report = await _run(session, _flaky)
        assert report.failed_pairs == 1
        assert report.judged_pairs == 2

    @pytest.mark.asyncio
    async def test_malformed_output_becomes_insufficient(self):
        async def _bad(messages):
            return "我觉得 A 更好", 10

        session = FakeSession(_experiment(), _runs())
        report = await _run(session, _bad)
        assert report.verdicts[0].outcome == OUTCOME_INSUFFICIENT
        assert report.gates[0].eligible is False

    @pytest.mark.asyncio
    async def test_all_failures_raise_not_silent(self):
        """全部失败必须报错，不能包装成"证据不足"的结论。"""

        async def _down(messages):
            raise RuntimeError("连接被拒")

        session = FakeSession(_experiment(), _runs())
        with pytest.raises(service.JudgeUnavailableError):
            await _run(session, _down)


class TestExtractJson:
    def test_plain_json(self):
        assert service._extract_json('{"winner":"A"}') == {"winner": "A"}

    def test_fenced_json(self):
        assert service._extract_json('```json\n{"winner":"A"}\n```') == {"winner": "A"}

    def test_json_with_prose(self):
        assert service._extract_json('结论如下：{"winner":"tie"} 以上。') == {"winner": "tie"}

    def test_no_json_raises(self):
        from app.core.agent.rsi.judgement import JudgeFormatError

        with pytest.raises(JudgeFormatError):
            service._extract_json("无法判断")
