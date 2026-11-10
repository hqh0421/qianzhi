"""成对盲评的确定性内核（FR-9）。

设计前提只有一句：**模型只输出受限结构，其余判断全部由代码算**。所以这一层
不碰模型、不碰数据库、不打日志，输入是"两份匿名的执行轨迹"，输出是
"候选相对基线更优/持平/更劣"。

三条口径必须写死，否则盲评就是自欺欺人：

1. **A/B 槽位由内容哈希决定，不用随机数**。同一 (实验, case, 候选) 永远得到同一
   个顺序，审计可重算；换成 `random.random()` 的话"那次为什么判候选更优"永远
   无法复盘。
2. **同一对必须互反各判一次，只认一致的结论**。判两次顺序相反还能得出同一个
   赢家，才说明 judge 看的是内容不是位置。两轮打架就记 `insufficient`，
   绝不用"取平均"和稀泥。
3. **证据引用要能在原文里找到**。judge 给的 quote 在对应槽位文本中匹配不上，
   这条证据作废；作废比例过半整条判定作废——模型编造证据时不能计入结论。

另外统计**位置偏差**：互反设计下"赢家总是 A 槽"的比例应接近 0.5。这里统计的是
**原始槽位赢家**而不是变体视角——一个总选 A 的 judge 在变体视角下表现为"两轮
结论相反"，只会被算成不一致；只有回到槽位才能看出它其实是在贴位置标签。
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

VERDICT_SLOT_A = "A"
VERDICT_SLOT_B = "B"
VERDICT_TIE = "tie"
ALLOWED_WINNERS = frozenset({VERDICT_SLOT_A, VERDICT_SLOT_B, VERDICT_TIE})

VARIANT_CANDIDATE = "candidate"
VARIANT_BASELINE = "baseline"

OUTCOME_BETTER = "better"
OUTCOME_SAME = "same"
OUTCOME_WORSE = "worse"
OUTCOME_INSUFFICIENT = "insufficient"

CANDIDATE_FIRST = "candidate_first"
BASELINE_FIRST = "baseline_first"

# 单条判定有效的最低置信度：低于此值不计入结论，但如实计数。
MIN_CONFIDENCE = 0.5
# 证据引用的最短匹配长度：太短的串（"是"/"OK"）在长文本里必然命中，等于没校验。
MIN_EVIDENCE_CHARS = 8
# 证据作废比例超过此值，整条判定作废（编造证据）。
MAX_UNVERIFIED_EVIDENCE_RATIO = 0.5
# 位置偏差门槛：样本足够且 A 槽胜率超过此值，判定 judge 贴位置标签。
POSITION_BIAS_MIN_ROUNDS = 6
POSITION_BIAS_RATIO = 0.75
# 结论为"更优/更劣"所需的最小净胜场差：1 场胜负不足以推翻基线。
MIN_NET_WINS = 2
# 不一致率超过此值，该候选整体结论不可用。
MAX_INCONSISTENT_RATIO = 0.3

CASE_TEXT_LIMIT = 4000


class JudgeFormatError(ValueError):
    """judge 返回值不符合契约（缺字段、枚举未知、置信度越界）。"""


@dataclass(frozen=True)
class RunView:
    """一条 run 的判定视图。只保留 judge 需要看的，不带变体身份以外的信息。"""

    variant: str
    case_id: str
    ok: bool
    output_excerpt: str = ""
    risk_level: str = "low"
    tags: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Evidence:
    """judge 给出的证据。quote 必须在对应槽位原文中可匹配。"""

    quote: str
    note: str = ""
    verified: bool = False


@dataclass(frozen=True)
class JudgeCall:
    """一轮 judge 的原始输出（已过格式校验，未做槽位解释）。"""

    winner: str
    confidence: float
    evidence: tuple[Evidence, ...] = ()
    reason: str = ""


@dataclass(frozen=True)
class BlindedPair:
    """一条 case 上基线与某候选的匿名对照。槽位分配由哈希决定。"""

    case_id: str
    candidate_id: str
    order: str
    slot_a: RunView
    slot_b: RunView
    risk_level: str = "low"
    tags: tuple[str, ...] = field(default_factory=tuple)

    @property
    def candidate_slot(self) -> str:
        return VERDICT_SLOT_A if self.order == CANDIDATE_FIRST else VERDICT_SLOT_B

    def slot_view(self, slot: str) -> RunView:
        return self.slot_a if slot == VERDICT_SLOT_A else self.slot_b

    def reversed(self) -> "BlindedPair":
        """互反判定的第二轮：交换槽位，顺序口径随之翻转。"""
        return BlindedPair(
            case_id=self.case_id,
            candidate_id=self.candidate_id,
            order=BASELINE_FIRST if self.order == CANDIDATE_FIRST else CANDIDATE_FIRST,
            slot_a=self.slot_b,
            slot_b=self.slot_a,
            risk_level=self.risk_level,
            tags=self.tags,
        )


@dataclass(frozen=True)
class PairJudgement:
    """一对（互反两轮）的最终判定。"""

    case_id: str
    candidate_id: str
    outcome: str
    confidence: float
    consistent: bool
    # 变体视角：candidate / baseline / tie，下标对应第 1、2 轮
    round_winners: tuple[str, ...] = ()
    # 原始槽位视角：A / B / tie，位置偏差只能从这里看出来
    slot_winners: tuple[str, ...] = ()
    evidence_for: tuple[str, ...] = ()
    evidence_against: tuple[str, ...] = ()
    reason: str = ""
    invalid_reason: str = ""

    @property
    def usable(self) -> bool:
        return self.outcome in {OUTCOME_BETTER, OUTCOME_SAME, OUTCOME_WORSE}


@dataclass(frozen=True)
class CandidateVerdict:
    """某候选在全任务集上的盲评结论。"""

    candidate_id: str
    outcome: str
    better_cases: int = 0
    same_cases: int = 0
    worse_cases: int = 0
    inconsistent_cases: int = 0
    position_bias: bool = False
    reasons: tuple[str, ...] = ()
    cases: tuple[PairJudgement, ...] = ()

    @property
    def total_cases(self) -> int:
        return self.better_cases + self.same_cases + self.worse_cases + self.inconsistent_cases


def blind_order(experiment_id: str, case_id: str, candidate_id: str) -> str:
    """内容派生的槽位顺序：同一三元组永远同一顺序，审计可重算。"""
    seed = f"{experiment_id}:{case_id}:{candidate_id}"
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return CANDIDATE_FIRST if digest[0] % 2 == 0 else BASELINE_FIRST


def build_pairs(
    *,
    experiment_id: str,
    runs: Sequence[RunView],
    candidate_ids: Sequence[str],
    risk_by_case: Mapping[str, str] | None = None,
    tags_by_case: Mapping[str, Sequence[str]] | None = None,
) -> list[BlindedPair]:
    """按 (候选, case) 构造盲评对。缺基线、某侧执行失败、输出为空的 case 一律跳过。

    跳过必须是显式的：调用方据 `missing_cases` 判断结论是否需要降级。候选自己执行
    失败不该靠 judge 兜底——那是执行质量问题，不是表达质量问题。
    """
    baseline_by_case: dict[str, RunView] = {}
    candidate_by_key: dict[tuple[str, str], RunView] = {}
    for run in runs:
        if run.variant == VARIANT_BASELINE:
            baseline_by_case[run.case_id] = run
        else:
            candidate_by_key[(run.variant, run.case_id)] = run

    risk_map = dict(risk_by_case or {})
    tag_map = {key: tuple(value) for key, value in (tags_by_case or {}).items()}

    pairs: list[BlindedPair] = []
    for candidate_id in candidate_ids:
        for case_id, baseline in baseline_by_case.items():
            candidate = candidate_by_key.get((candidate_id, case_id))
            if candidate is None or not candidate.ok or not baseline.ok:
                continue
            if not _has_content(baseline) or not _has_content(candidate):
                continue
            order = blind_order(experiment_id, case_id, candidate_id)
            first, second = (candidate, baseline) if order == CANDIDATE_FIRST else (baseline, candidate)
            pairs.append(
                BlindedPair(
                    case_id=case_id,
                    candidate_id=candidate_id,
                    order=order,
                    slot_a=first,
                    slot_b=second,
                    risk_level=risk_map.get(case_id, baseline.risk_level),
                    tags=tag_map.get(case_id, baseline.tags),
                )
            )
    return pairs


def skipped_cases(
    *,
    runs: Sequence[RunView],
    candidate_ids: Sequence[str],
) -> dict[str, tuple[str, ...]]:
    """每个候选无法进入盲评的 case 及原因，用于结论降级说明。"""
    baseline_by_case = {run.case_id: run for run in runs if run.variant == VARIANT_BASELINE}
    candidate_by_key = {
        (run.variant, run.case_id): run for run in runs if run.variant != VARIANT_BASELINE
    }
    result: dict[str, tuple[str, ...]] = {}
    for candidate_id in candidate_ids:
        missing: list[str] = []
        for case_id, baseline in baseline_by_case.items():
            candidate = candidate_by_key.get((candidate_id, case_id))
            if candidate is None:
                missing.append(f"{case_id}:无执行记录")
            elif not baseline.ok:
                missing.append(f"{case_id}:基线失败")
            elif not candidate.ok:
                missing.append(f"{case_id}:候选失败")
            elif not _has_content(baseline) or not _has_content(candidate):
                missing.append(f"{case_id}:输出为空")
        result[candidate_id] = tuple(missing)
    return result


def parse_judge_payload(payload: Any) -> JudgeCall:
    """严格解析 judge 输出。任何不确定都抛错，绝不猜测意图。"""
    if not isinstance(payload, dict):
        raise JudgeFormatError("judge 返回值应为 JSON 对象")
    winner = payload.get("winner")
    if not isinstance(winner, str) or winner not in ALLOWED_WINNERS:
        raise JudgeFormatError(f"winner 非法: {winner!r}，只接受 A/B/tie")
    raw_confidence = payload.get("confidence", 1.0)
    try:
        confidence = float(raw_confidence)
    except (TypeError, ValueError) as exc:
        raise JudgeFormatError(f"confidence 非数值: {raw_confidence!r}") from exc
    if not 0.0 <= confidence <= 1.0:
        raise JudgeFormatError(f"confidence 越界: {confidence}")

    evidence: list[Evidence] = []
    raw_evidence = payload.get("evidence") or []
    if not isinstance(raw_evidence, list):
        raise JudgeFormatError("evidence 应为数组")
    for item in raw_evidence:
        if isinstance(item, str):
            quote = item.strip()
            if quote:
                evidence.append(Evidence(quote=quote))
            continue
        if not isinstance(item, dict):
            raise JudgeFormatError(f"evidence 条目类型非法: {type(item).__name__}")
        quote = str(item.get("quote") or "").strip()
        if not quote:
            continue
        evidence.append(Evidence(quote=quote, note=str(item.get("note") or "").strip()))

    return JudgeCall(
        winner=winner,
        confidence=confidence,
        evidence=tuple(evidence),
        reason=str(payload.get("reason") or "").strip(),
    )


def verify_evidence(pair: BlindedPair, slot: str, evidence: Sequence[Evidence]) -> tuple[Evidence, ...]:
    """把 quote 回到对应槽位原文里比对，只有真出现的才算有效证据。"""
    haystack = _normalize(pair.slot_view(slot).output_excerpt)
    verified: list[Evidence] = []
    for item in evidence:
        needle = _normalize(item.quote)
        hit = len(needle) >= MIN_EVIDENCE_CHARS and needle in haystack
        verified.append(Evidence(quote=item.quote, note=item.note, verified=hit))
    return tuple(verified)


def resolve_pair(
    pair: BlindedPair,
    first_round: JudgeCall,
    second_round: JudgeCall | None = None,
) -> PairJudgement:
    """把互反两轮判定归约到候选视角。

    只有两轮都指向同一方（或都是 tie）才认为一致；缺第二轮时按单轮处理并把置信度
    打折——调用方据此决定是否采信，本函数不替它做取舍。
    """
    rounds = [first_round] if second_round is None else [first_round, second_round]
    round_winners: list[str] = []
    slot_winners: list[str] = []

    for index, call in enumerate(rounds):
        current = pair if index == 0 else pair.reversed()
        slot_winners.append(call.winner)
        round_winners.append(_map_winner_to_variant(current, call.winner))

    base = PairJudgement(
        case_id=pair.case_id,
        candidate_id=pair.candidate_id,
        outcome=OUTCOME_INSUFFICIENT,
        confidence=0.0,
        consistent=len(set(round_winners)) == 1,
        round_winners=tuple(round_winners),
        slot_winners=tuple(slot_winners),
    )

    # 两轮结论相反（且都不是平局）：judge 不可信，直接作废。
    if len(round_winners) == 2 and len(set(round_winners)) == 2 and VERDICT_TIE not in round_winners:
        return _replace(
            base,
            invalid_reason="两轮互反判定结论相反，judge 不可信",
        )

    # 证据校验：只看指向非平局赢家的那一轮，且必须能在赢家原文里找到。
    evidence_for: list[str] = []
    evidence_against: list[str] = []
    for index, call in enumerate(rounds):
        current = pair if index == 0 else pair.reversed()
        if call.winner == VERDICT_TIE or not call.evidence:
            continue
        verified = verify_evidence(current, call.winner, call.evidence)
        unverified = sum(1 for item in verified if not item.verified)
        if verified and unverified / len(verified) > MAX_UNVERIFIED_EVIDENCE_RATIO:
            return _replace(base, invalid_reason="证据多数无法在原文中定位，疑似编造")
        hits = [item.quote for item in verified if item.verified]
        if _map_winner_to_variant(current, call.winner) == VARIANT_CANDIDATE:
            evidence_for.extend(hits)
        else:
            evidence_against.extend(hits)

    confidence = (
        min(call.confidence for call in rounds)
        if len(rounds) == 2
        else rounds[0].confidence * 0.75
    )
    if confidence < MIN_CONFIDENCE:
        return _replace(
            base,
            confidence=confidence,
            invalid_reason=f"置信度 {confidence:.2f} 低于门槛 {MIN_CONFIDENCE}",
        )

    # 一致时取第一轮结论；两轮里有一轮平局时，取非平局那轮的结论。
    winner = next((item for item in round_winners if item != VERDICT_TIE), VERDICT_TIE)
    outcome = {
        VARIANT_CANDIDATE: OUTCOME_BETTER,
        VARIANT_BASELINE: OUTCOME_WORSE,
        VERDICT_TIE: OUTCOME_SAME,
    }[winner]

    return _replace(
        base,
        outcome=outcome,
        confidence=confidence,
        evidence_for=tuple(evidence_for),
        evidence_against=tuple(evidence_against),
        reason=rounds[0].reason,
    )


def aggregate_candidate(
    candidate_id: str,
    judgements: Sequence[PairJudgement],
) -> CandidateVerdict:
    """聚合某候选的逐 case 判定。位置偏差、不一致率、净胜场差全在这里收口。"""
    better = sum(1 for item in judgements if item.outcome == OUTCOME_BETTER)
    same = sum(1 for item in judgements if item.outcome == OUTCOME_SAME)
    worse = sum(1 for item in judgements if item.outcome == OUTCOME_WORSE)
    insufficient = sum(1 for item in judgements if item.outcome == OUTCOME_INSUFFICIENT)

    if not judgements:
        return CandidateVerdict(
            candidate_id=candidate_id,
            outcome=OUTCOME_INSUFFICIENT,
            reasons=("没有可判定的对照对（基线或候选执行失败/输出为空）",),
            cases=tuple(judgements),
        )

    bias = detect_position_bias(judgements)
    inconsistent_ratio = insufficient / len(judgements)
    reasons: list[str] = []

    blocked = False
    if bias:
        blocked = True
        reasons.append(
            f"位置偏差：judge 在原始槽位上偏好 A（>{POSITION_BIAS_RATIO:.0%}），结论不可采信"
        )
    if inconsistent_ratio > MAX_INCONSISTENT_RATIO:
        blocked = True
        reasons.append(
            f"不一致率 {inconsistent_ratio:.0%} 超过 {MAX_INCONSISTENT_RATIO:.0%}，判定不稳定"
        )

    if blocked:
        outcome = OUTCOME_INSUFFICIENT
    elif better - worse >= MIN_NET_WINS:
        outcome = OUTCOME_BETTER
        reasons.append(f"净胜 {better - worse} 场（优 {better} / 平 {same} / 劣 {worse}）")
    elif worse - better >= MIN_NET_WINS:
        outcome = OUTCOME_WORSE
        reasons.append(f"净负 {worse - better} 场（优 {better} / 平 {same} / 劣 {worse}）")
    else:
        outcome = OUTCOME_SAME
        reasons.append(
            f"净胜场差不足 {MIN_NET_WINS}（优 {better} / 平 {same} / 劣 {worse}），视为持平"
        )

    return CandidateVerdict(
        candidate_id=candidate_id,
        outcome=outcome,
        better_cases=better,
        same_cases=same,
        worse_cases=worse,
        inconsistent_cases=insufficient,
        position_bias=bias,
        reasons=tuple(reasons),
        cases=tuple(judgements),
    )


def detect_position_bias(judgements: Iterable[PairJudgement]) -> bool:
    """位置偏差检测：统计"原始槽位赢家是 A"的轮次占比。

    统计范围包含被判不一致的轮次——正是这些轮次暴露了"总选 A"的 judge。
    """
    slot_a = 0
    total = 0
    for item in judgements:
        for winner in item.slot_winners:
            if winner == VERDICT_TIE:
                continue
            total += 1
            if winner == VERDICT_SLOT_A:
                slot_a += 1
    if total < POSITION_BIAS_MIN_ROUNDS:
        return False
    return slot_a / total > POSITION_BIAS_RATIO


def build_pair_payloads(pair: BlindedPair, task_text: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """给 judge 的两份正文。调用方要对第二轮评测时，先 `pair.reversed()` 再取。"""
    payload_a = {"task": task_text, "output": pair.slot_a.output_excerpt[:CASE_TEXT_LIMIT]}
    payload_b = {"task": task_text, "output": pair.slot_b.output_excerpt[:CASE_TEXT_LIMIT]}
    return payload_a, payload_b


def _map_winner_to_variant(pair: BlindedPair, winner: str) -> str:
    """把槽位赢家翻译成变体视角。pair 已 reverse 时其 candidate_slot 自动翻转。"""
    if winner == VERDICT_TIE:
        return VERDICT_TIE
    return VARIANT_CANDIDATE if winner == pair.candidate_slot else VARIANT_BASELINE


def _has_content(run: RunView) -> bool:
    return bool(_normalize(run.output_excerpt))


def _replace(base: PairJudgement, **changes: Any) -> PairJudgement:
    from dataclasses import replace

    return replace(base, **changes)


_WHITESPACE = re.compile(r"\s+")


def _normalize(text: str) -> str:
    """证据比对前做空白折叠：模型常把换行/缩进改掉，不应因此判失败。"""
    return _WHITESPACE.sub(" ", (text or "")).strip()


__all__ = [
    "ALLOWED_WINNERS",
    "BASELINE_FIRST",
    "CANDIDATE_FIRST",
    "CASE_TEXT_LIMIT",
    "BlindedPair",
    "CandidateVerdict",
    "Evidence",
    "JudgeCall",
    "JudgeFormatError",
    "MAX_INCONSISTENT_RATIO",
    "MIN_CONFIDENCE",
    "MIN_EVIDENCE_CHARS",
    "MIN_NET_WINS",
    "OUTCOME_BETTER",
    "OUTCOME_INSUFFICIENT",
    "OUTCOME_SAME",
    "OUTCOME_WORSE",
    "POSITION_BIAS_RATIO",
    "PairJudgement",
    "RunView",
    "VARIANT_BASELINE",
    "VARIANT_CANDIDATE",
    "aggregate_candidate",
    "blind_order",
    "build_pair_payloads",
    "build_pairs",
    "detect_position_bias",
    "parse_judge_payload",
    "resolve_pair",
    "skipped_cases",
    "verify_evidence",
]
