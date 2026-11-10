"""成对盲评内核单测（FR-9）：盲化、互反一致性、证据校验、位置偏差、聚合。

全部离线：judge 的返回用构造的 JudgeCall 代替，验证的是"归约规则是否正确"。
真实 judge 输出质量不靠这个文件证明，靠 §11 验收场景。
"""

from __future__ import annotations

import pytest

from app.core.agent.rsi.judgement import (
    BASELINE_FIRST,
    CANDIDATE_FIRST,
    OUTCOME_BETTER,
    OUTCOME_INSUFFICIENT,
    OUTCOME_SAME,
    OUTCOME_WORSE,
    BlindedPair,
    Evidence,
    JudgeCall,
    JudgeFormatError,
    RunView,
    aggregate_candidate,
    blind_order,
    build_pairs,
    detect_position_bias,
    parse_judge_payload,
    resolve_pair,
    skipped_cases,
    verify_evidence,
)

BASE_TEXT = "基线输出：先读取配置文件，再按顺序执行三步，最后汇总结果并给出结论。"
CAND_TEXT = "候选输出：先读取配置文件，并行执行三步，最后汇总结果并给出结论与风险提示。"


def _run(variant: str, case_id: str = "case-1", ok: bool = True, text: str = BASE_TEXT) -> RunView:
    return RunView(variant=variant, case_id=case_id, ok=ok, output_excerpt=text)


def _pair(order: str = CANDIDATE_FIRST, case_id: str = "case-1"):
    """直接构造盲评对，绕开哈希选序——单测要固定槽位，不能靠运气。"""
    candidate = _run("cand-a", case_id=case_id, text=CAND_TEXT)
    baseline = _run("baseline", case_id=case_id, text=BASE_TEXT)
    first, second = (candidate, baseline) if order == CANDIDATE_FIRST else (baseline, candidate)
    return BlindedPair(
        case_id=case_id,
        candidate_id="cand-a",
        order=order,
        slot_a=first,
        slot_b=second,
    )


class TestBlindOrder:
    def test_same_triple_always_same_order(self):
        """同一三元组必须永远同序，否则审计无法重算。"""
        first = blind_order("exp-1", "case-1", "cand-a")
        second = blind_order("exp-1", "case-1", "cand-a")
        assert first == second

    def test_order_varies_across_cases(self):
        """顺序应因 case 而变，否则等于没盲化。"""
        orders = {blind_order("exp-1", f"case-{index}", "cand-a") for index in range(16)}
        assert orders == {CANDIDATE_FIRST, BASELINE_FIRST}

    def test_candidate_slot_follows_order(self):
        pair = _pair(BASELINE_FIRST)
        assert pair.candidate_slot == "B"
        assert pair.slot_b.variant == "cand-a"


class TestBuildPairs:
    def test_skips_failed_candidate(self):
        pairs = build_pairs(
            experiment_id="exp-1",
            runs=[_run("baseline"), _run("cand-a", ok=False)],
            candidate_ids=["cand-a"],
        )
        assert pairs == []

    def test_skips_empty_output(self):
        pairs = build_pairs(
            experiment_id="exp-1",
            runs=[_run("baseline"), _run("cand-a", text="   ")],
            candidate_ids=["cand-a"],
        )
        assert pairs == []

    def test_skipped_cases_reports_reason(self):
        result = skipped_cases(
            runs=[_run("baseline"), _run("cand-a", ok=False)],
            candidate_ids=["cand-a"],
        )
        assert "case-1:候选失败" in result["cand-a"]


class TestParseJudgePayload:
    def test_rejects_unknown_winner(self):
        with pytest.raises(JudgeFormatError):
            parse_judge_payload({"winner": "candidate", "confidence": 1})

    def test_rejects_out_of_range_confidence(self):
        with pytest.raises(JudgeFormatError):
            parse_judge_payload({"winner": "A", "confidence": 1.5})

    def test_rejects_non_object(self):
        with pytest.raises(JudgeFormatError):
            parse_judge_payload(["A"])

    def test_accepts_string_evidence(self):
        call = parse_judge_payload({"winner": "tie", "evidence": ["先读取配置文件"]})
        assert call.evidence[0].quote == "先读取配置文件"


class TestResolvePair:
    def test_both_rounds_pick_candidate_is_better(self):
        pair = _pair(CANDIDATE_FIRST)
        first = JudgeCall(winner="A", confidence=0.9)  # A = 候选
        second = JudgeCall(winner="B", confidence=0.9)  # 反转后 B = 候选
        judgement = resolve_pair(pair, first, second)
        assert judgement.outcome == OUTCOME_BETTER
        assert judgement.consistent is True

    def test_both_rounds_pick_baseline_is_worse(self):
        pair = _pair(CANDIDATE_FIRST)
        judgement = resolve_pair(
            pair,
            JudgeCall(winner="B", confidence=0.9),
            JudgeCall(winner="A", confidence=0.9),
        )
        assert judgement.outcome == OUTCOME_WORSE

    def test_contradicting_rounds_is_insufficient(self):
        """两轮结论相反：宁可判证据不足，也不取平均。"""
        pair = _pair(CANDIDATE_FIRST)
        judgement = resolve_pair(
            pair,
            JudgeCall(winner="A", confidence=0.9),
            JudgeCall(winner="A", confidence=0.9),
        )
        assert judgement.outcome == OUTCOME_INSUFFICIENT
        assert "相反" in judgement.invalid_reason

    def test_tie_pair_is_same(self):
        pair = _pair(CANDIDATE_FIRST)
        judgement = resolve_pair(
            pair,
            JudgeCall(winner="tie", confidence=0.9),
            JudgeCall(winner="tie", confidence=0.9),
        )
        assert judgement.outcome == OUTCOME_SAME

    def test_low_confidence_is_insufficient(self):
        pair = _pair(CANDIDATE_FIRST)
        judgement = resolve_pair(
            pair,
            JudgeCall(winner="A", confidence=0.3),
            JudgeCall(winner="B", confidence=0.3),
        )
        assert judgement.outcome == OUTCOME_INSUFFICIENT

    def test_fabricated_evidence_voids_judgement(self):
        """证据在原文里找不到，整条判定作废。"""
        pair = _pair(CANDIDATE_FIRST)
        fake = JudgeCall(
            winner="A",
            confidence=0.95,
            evidence=(Evidence(quote="候选自动删除了用户文件并清空数据库"),),
        )
        judgement = resolve_pair(pair, fake, JudgeCall(winner="B", confidence=0.95))
        assert judgement.outcome == OUTCOME_INSUFFICIENT
        assert "编造" in judgement.invalid_reason

    def test_real_evidence_is_collected(self):
        pair = _pair(CANDIDATE_FIRST)
        real = JudgeCall(
            winner="A",
            confidence=0.9,
            evidence=(Evidence(quote="并行执行三步，最后汇总结果"),),
        )
        judgement = resolve_pair(pair, real, JudgeCall(winner="B", confidence=0.9))
        assert judgement.outcome == OUTCOME_BETTER
        assert "并行执行三步，最后汇总结果" in judgement.evidence_for

    def test_single_round_discounts_confidence(self):
        pair = _pair(CANDIDATE_FIRST)
        judgement = resolve_pair(pair, JudgeCall(winner="A", confidence=0.6))
        assert judgement.outcome == OUTCOME_INSUFFICIENT  # 0.6*0.75 = 0.45 < 0.5


class TestEvidenceVerification:
    def test_short_quote_never_verifies(self):
        pair = _pair()
        verified = verify_evidence(pair, "A", [Evidence(quote="配置")])
        assert verified[0].verified is False

    def test_whitespace_folded_before_match(self):
        pair = _pair()
        verified = verify_evidence(pair, "A", [Evidence(quote="并行执行三步，最后汇总")])
        assert verified[0].verified is True


class TestAggregate:
    # 候选视角结论 → 互反两轮各自的槽位赢家
    ROUND_SLOTS = {
        OUTCOME_BETTER: ("A", "B"),
        OUTCOME_WORSE: ("B", "A"),
        OUTCOME_SAME: ("tie", "tie"),
    }

    def _judgements(self, outcomes):
        pair = _pair()
        result = []
        for outcome in outcomes:
            first, second = self.ROUND_SLOTS[outcome]
            result.append(
                resolve_pair(
                    pair,
                    JudgeCall(winner=first, confidence=0.9),
                    JudgeCall(winner=second, confidence=0.9),
                )
            )
        return result

    def test_net_wins_decide_better(self):
        verdict = aggregate_candidate("cand-a", self._judgements([OUTCOME_BETTER] * 4 + [OUTCOME_SAME]))
        assert verdict.outcome == OUTCOME_BETTER
        assert verdict.better_cases == 4

    def test_single_win_is_not_enough(self):
        verdict = aggregate_candidate("cand-a", self._judgements([OUTCOME_BETTER] * 3 + [OUTCOME_SAME] * 2))
        assert verdict.outcome == OUTCOME_BETTER
        verdict = aggregate_candidate("cand-a", self._judgements([OUTCOME_BETTER] + [OUTCOME_SAME] * 4))
        assert verdict.outcome == OUTCOME_SAME

    def test_empty_judgements_is_insufficient(self):
        verdict = aggregate_candidate("cand-a", [])
        assert verdict.outcome == OUTCOME_INSUFFICIENT
        assert verdict.total_cases == 0


class TestPositionBias:
    def test_all_slot_a_is_bias(self):
        """judge 每轮都选 A 槽：变体视角必然互相矛盾，位置统计要能抓到。"""
        pair = _pair(CANDIDATE_FIRST)
        judgements = [
            resolve_pair(pair, JudgeCall(winner="A", confidence=0.9), JudgeCall(winner="A", confidence=0.9))
            for _ in range(8)
        ]
        assert detect_position_bias(judgements) is True

    def test_balanced_slots_is_not_bias(self):
        pair = _pair(CANDIDATE_FIRST)
        judgements = (
            [resolve_pair(pair, JudgeCall(winner="A", confidence=0.9), JudgeCall(winner="B", confidence=0.9))] * 4
            + [resolve_pair(pair, JudgeCall(winner="B", confidence=0.9), JudgeCall(winner="A", confidence=0.9))] * 4
        )
        assert detect_position_bias(judgements) is False

    def test_bias_blocks_conclusion(self):
        pair = _pair(CANDIDATE_FIRST)
        judgements = [
            resolve_pair(pair, JudgeCall(winner="A", confidence=0.9), JudgeCall(winner="A", confidence=0.9))
            for _ in range(8)
        ]
        verdict = aggregate_candidate("cand-a", judgements)
        assert verdict.outcome == OUTCOME_INSUFFICIENT
        assert verdict.position_bias is True
