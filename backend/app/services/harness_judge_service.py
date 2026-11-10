"""成对盲评与回归门禁的服务编排（FR-9/FR-10）。

职责边界：这一层只做"串起来"——取 run、组盲评对、调 judge、归约、落库、写审计。
所有判定规则在 `rsi.judgement` 与 `rsi.regression` 两个纯模块里，这里不重复实现，
否则单测覆盖不到、规则会出现两份。

三个刻意的取舍：

1. **judge 可注入**。默认走千智模型网关，单测注入假 judge。不联网也能验证编排
   逻辑（重跑幂等、失败降级、token 归集）。
2. **单对失败不中断整批**。一条 case 的 judge 崩了不该让整个实验白跑；它记为
   `insufficient` 并计入不一致率，由门禁决定是否还能放行。但**全部失败**要抛错，
   因为那说明 judge 通道本身坏了，静默返回"证据不足"是把故障包装成结论。
3. **重跑是覆盖，不是追加**。同一实验重复触发判定会先清掉旧明细，避免
   "表里有 12 条判定、实际只有 6 对"这种对不上账的状态。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Mapping, Sequence

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.rsi.judgement import (
    OUTCOME_INSUFFICIENT,
    BlindedPair,
    CandidateVerdict,
    JudgeCall,
    JudgeFormatError,
    PairJudgement,
    RunView,
    aggregate_candidate,
    build_pair_payloads,
    build_pairs,
    parse_judge_payload,
    resolve_pair,
    skipped_cases,
)
from app.core.agent.rsi.regression import (
    MAX_COST_RATIO,
    CaseMeta,
    ExecutionStats,
    GateVerdict,
    evaluate_all,
    overall_recommendation,
)
from app.core.agent.rsi.report import OptimizationReport
from app.libs.logging import get_logger
from app.models.harness_experiment import HarnessExperiment, HarnessExperimentRun
from app.models.harness_judgement import HarnessExperimentVerdict, HarnessJudgement
from app.models.model_config import ModelConfig
from app.services import identity_service

logger = get_logger("services.harness_judge")

AUDIT_RESOURCE_TYPE = "harness_experiment"

# judge 调用签名：(messages) -> (content, tokens)
JudgeCaller = Callable[[Sequence[dict[str, Any]]], Awaitable[tuple[str, int]]]

JUDGE_SYSTEM_PROMPT = """你是独立第三方评审，负责比较同一个任务的两份执行结果（编号 A、B）。

规则：
1. 只比较内容质量是否更贴合任务目标，不推测哪一份来自哪个系统。
2. 只输出一个 JSON 对象，不要 markdown 代码块，不要额外解释。
3. JSON 字段：
   - "winner": "A" 或 "B" 或 "tie"
   - "confidence": 0 到 1 的小数，表示你对判断的把握
   - "evidence": 数组，每项 {"quote": "...", "note": "..."}；
     quote 必须从**获胜方**原文中逐字摘录，长度不少于 8 个字，不得改写或概括。
     找不到可摘录的原文时给空数组。
   - "reason": 一句话说明判断依据

若两份质量相当就选 "tie"，不要为了给结论而勉强分高下。"""


class JudgeNotReadyError(ValueError):
    """实验未结束，无法判定。"""


class JudgeUnavailableError(RuntimeError):
    """judge 通道整体不可用（凭证缺失、全部调用失败）。"""


@dataclass(frozen=True)
class JudgeReport:
    """一次判定的完整结果，供报告与面板消费。"""

    experiment_id: str
    recommendation: str
    verdicts: tuple[CandidateVerdict, ...]
    gates: tuple[GateVerdict, ...]
    judged_pairs: int = 0
    failed_pairs: int = 0
    skipped: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    judge_tokens: int = 0

    @property
    def gate_by_candidate(self) -> dict[str, GateVerdict]:
        return {gate.candidate_id: gate for gate in self.gates}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _new_id() -> str:
    from uuid import uuid4

    return uuid4().hex[:24]


async def resolve_judge_model(
    session: AsyncSession, *, workspace_id: str, model_config_id: str
) -> ModelConfig:
    """取 judge 模型配置。必须是本工作区已启用、非 mock、有凭证的 LLM。"""
    model = (
        await session.execute(
            select(ModelConfig).where(
                ModelConfig.workspace_id == workspace_id,
                ModelConfig.model_type == "llm",
                ModelConfig.enabled.is_(True),
                ModelConfig.id == model_config_id,
            )
        )
    ).scalars().first()
    if model is None:
        raise JudgeUnavailableError(f"judge 模型不存在或未启用：{model_config_id}")
    if model.provider_id == "mock" or not str(model.api_key or "").strip():
        raise JudgeUnavailableError("judge 模型未配置真实凭证，盲评必须用真实模型")
    return model


def default_judge_caller(model: ModelConfig) -> JudgeCaller:
    """把模型配置包成 judge 调用器。导入放函数内，避免测试环境加载供应商依赖。"""
    from app.core.agent.subagent import _call_subagent_model

    async def _call(messages: Sequence[dict[str, Any]]) -> tuple[str, int]:
        content, tokens, _, _ = await _call_subagent_model(
            list(messages), model.model, model, tools=None
        )
        return content, int(tokens.get("total") or 0)

    return _call


async def judge_experiment(
    session: AsyncSession,
    *,
    workspace_id: str,
    experiment_id: str,
    judge_model: ModelConfig,
    judge_caller: JudgeCaller | None = None,
    case_meta_by_id: Mapping[str, CaseMeta] | None = None,
    forbidden_by_candidate: Mapping[str, Sequence[str]] | None = None,
    max_cost_ratio: float = MAX_COST_RATIO,
    actor_id: str | None = None,
) -> JudgeReport:
    """对已结束的实验跑成对盲评 + 回归门禁，并落库。

    调用前实验必须已落终态：跑到一半的实验判定出来的结论没有意义，而且会与
    仍在更新的 run 结果互相覆盖。
    """
    experiment = (
        await session.execute(
            select(HarnessExperiment).where(
                HarnessExperiment.id == experiment_id,
                HarnessExperiment.workspace_id == workspace_id,
            )
        )
    ).scalars().first()
    if experiment is None:
        raise LookupError("实验不存在")
    if experiment.status not in {"succeeded", "failed", "cancelled"}:
        raise JudgeNotReadyError(f"实验状态为 {experiment.status}，需结束后才能判定")

    runs = (
        await session.execute(
            select(HarnessExperimentRun).where(
                HarnessExperimentRun.experiment_id == experiment.id
            )
        )
    ).scalars().all()
    if not runs:
        raise JudgeNotReadyError("实验没有执行记录，无法判定")

    caller = judge_caller or default_judge_caller(judge_model)
    candidate_ids = [
        str(item.get("candidateId") or "") for item in (experiment.candidates or [])
    ]
    candidate_ids = [item for item in candidate_ids if item]

    run_views = [
        RunView(
            variant=run.variant,
            case_id=run.case_id,
            ok=run.status == "succeeded",
            output_excerpt=run.output_excerpt or "",
        )
        for run in runs
    ]
    meta_map = dict(case_meta_by_id or {}) or _case_meta_from_task_set(experiment)
    pairs = build_pairs(
        experiment_id=experiment.id,
        runs=run_views,
        candidate_ids=candidate_ids,
        risk_by_case={case_id: meta.risk_level for case_id, meta in meta_map.items()},
        tags_by_case={case_id: meta.tags for case_id, meta in meta_map.items()},
    )
    if not pairs:
        raise JudgeNotReadyError("没有可判定的对照对：基线或候选均未成功产出")

    task_text_by_case = _task_text_by_case(experiment)
    judgement_by_candidate: dict[str, list[PairJudgement]] = {item: [] for item in candidate_ids}
    tokens_by_candidate: dict[str, int] = {item: 0 for item in candidate_ids}
    rows: list[HarnessJudgement] = []
    failed_pairs = 0

    for pair in pairs:
        judgement, tokens = await _judge_pair(
            pair,
            caller=caller,
            task_text=task_text_by_case.get(pair.case_id, ""),
        )
        if judgement.outcome == OUTCOME_INSUFFICIENT and tokens == 0:
            failed_pairs += 1
        judgement_by_candidate.setdefault(pair.candidate_id, []).append(judgement)
        tokens_by_candidate[pair.candidate_id] = (
            tokens_by_candidate.get(pair.candidate_id, 0) + tokens
        )
        rows.append(
            HarnessJudgement(
                id=_new_id(),
                experiment_id=experiment.id,
                workspace_id=workspace_id,
                candidate_id=pair.candidate_id,
                case_id=pair.case_id,
                slot_order=pair.order,
                outcome=judgement.outcome,
                confidence=judgement.confidence,
                consistent=judgement.consistent,
                round_winners=list(judgement.round_winners),
                slot_winners=list(judgement.slot_winners),
                evidence_for=list(judgement.evidence_for),
                evidence_against=list(judgement.evidence_against),
                reason=judgement.reason[:500],
                invalid_reason=judgement.invalid_reason[:200],
                judge_tokens=tokens,
            )
        )

    if failed_pairs == len(pairs):
        raise JudgeUnavailableError("全部对照对判定失败，judge 通道不可用")

    verdicts = tuple(
        aggregate_candidate(candidate_id, judgement_by_candidate.get(candidate_id, []))
        for candidate_id in candidate_ids
    )
    baseline_stats, stats_by_candidate = _execution_stats(runs, candidate_ids)
    gates = evaluate_all(
        verdicts=verdicts,
        case_meta_by_id=meta_map,
        baseline_stats=baseline_stats,
        candidate_stats_by_id=stats_by_candidate,
        forbidden_by_candidate=forbidden_by_candidate,
        max_cost_ratio=max_cost_ratio,
    )

    total_judge_tokens = sum(tokens_by_candidate.values())
    await _persist(
        session,
        experiment=experiment,
        workspace_id=workspace_id,
        rows=rows,
        verdicts=verdicts,
        gates=gates,
        tokens_by_candidate=tokens_by_candidate,
        total_judge_tokens=total_judge_tokens,
    )
    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="harness_rsi.judge",
        resource_type=AUDIT_RESOURCE_TYPE,
        resource_id=experiment.id,
        metadata={
            "pairs": len(pairs),
            "failedPairs": failed_pairs,
            "candidates": len(verdicts),
            "recommendation": overall_recommendation(gates),
            "judgeTokens": total_judge_tokens,
            "eligible": [gate.candidate_id for gate in gates if gate.eligible],
        },
    )
    await session.commit()

    report = JudgeReport(
        experiment_id=experiment.id,
        recommendation=overall_recommendation(gates),
        verdicts=verdicts,
        gates=gates,
        judged_pairs=len(pairs),
        failed_pairs=failed_pairs,
        skipped=skipped_cases(runs=run_views, candidate_ids=candidate_ids),
        judge_tokens=total_judge_tokens,
    )
    logger.info(
        "harness_rsi.judged experiment=%s pairs=%d failed=%d recommendation=%s tokens=%d",
        experiment.id,
        len(pairs),
        failed_pairs,
        report.recommendation,
        total_judge_tokens,
    )
    return report


async def build_optimization_report(
    session: AsyncSession, *, workspace_id: str, experiment_id: str
) -> OptimizationReport:
    """组装优化对比报告（FR-12）。只复述已落库的判定，不重新判定。"""
    from app.core.agent.rsi.report import build_report

    experiment = (
        await session.execute(
            select(HarnessExperiment).where(
                HarnessExperiment.id == experiment_id,
                HarnessExperiment.workspace_id == workspace_id,
            )
        )
    ).scalars().first()
    if experiment is None:
        raise LookupError("实验不存在")

    runs = (
        await session.execute(
            select(HarnessExperimentRun).where(
                HarnessExperimentRun.experiment_id == experiment.id
            )
        )
    ).scalars().all()
    verdict_rows, judgement_rows = await load_report(
        session, workspace_id=workspace_id, experiment_id=experiment_id
    )
    return build_report(
        experiment=experiment,
        runs=list(runs),
        verdict_rows=verdict_rows,
        judgement_rows=judgement_rows,
    )


async def load_report(
    session: AsyncSession, *, workspace_id: str, experiment_id: str
) -> tuple[list[HarnessExperimentVerdict], list[HarnessJudgement]]:
    """读回已落库的判定结果：面板与报告只读这里，不重算。"""
    verdicts = (
        await session.execute(
            select(HarnessExperimentVerdict)
            .where(
                HarnessExperimentVerdict.experiment_id == experiment_id,
                HarnessExperimentVerdict.workspace_id == workspace_id,
            )
            .order_by(HarnessExperimentVerdict.candidate_id)
        )
    ).scalars().all()
    judgements = (
        await session.execute(
            select(HarnessJudgement)
            .where(
                HarnessJudgement.experiment_id == experiment_id,
                HarnessJudgement.workspace_id == workspace_id,
            )
            .order_by(HarnessJudgement.candidate_id, HarnessJudgement.case_id)
        )
    ).scalars().all()
    return list(verdicts), list(judgements)


async def _judge_pair(
    pair: BlindedPair,
    *,
    caller: JudgeCaller,
    task_text: str,
) -> tuple[PairJudgement, int]:
    """对一对跑互反两轮。任何一轮调用或解析失败都退化为单轮/无结论。"""
    tokens = 0
    rounds: list[JudgeCall] = []
    for index in range(2):
        current = pair if index == 0 else pair.reversed()
        payload_a, payload_b = build_pair_payloads(current, task_text)
        messages = [
            {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps(
                    {"task": task_text[:2000], "A": payload_a, "B": payload_b},
                    ensure_ascii=False,
                ),
            },
        ]
        try:
            content, used = await caller(messages)
        except Exception as exc:  # noqa: BLE001 - judge 通道异常一律降级
            logger.warning(
                "harness_rsi.judge_call_failed pair=%s error=%s", pair.case_id, str(exc)[:200]
            )
            return _insufficient(pair, f"judge 调用失败：{str(exc)[:120]}"), tokens
        tokens += used
        try:
            rounds.append(parse_judge_payload(_extract_json(content)))
        except JudgeFormatError as exc:
            logger.warning(
                "harness_rsi.judge_format_invalid pair=%s error=%s", pair.case_id, str(exc)[:200]
            )
            return _insufficient(pair, f"judge 输出不合契约：{str(exc)[:120]}"), tokens

    return resolve_pair(pair, rounds[0], rounds[1] if len(rounds) > 1 else None), tokens


def _insufficient(pair: BlindedPair, reason: str) -> PairJudgement:
    return PairJudgement(
        case_id=pair.case_id,
        candidate_id=pair.candidate_id,
        outcome=OUTCOME_INSUFFICIENT,
        confidence=0.0,
        consistent=False,
        invalid_reason=reason[:200],
    )


def _extract_json(content: str) -> Any:
    """容忍模型把 JSON 包在代码块或解释文字里，但绝不猜测字段含义。"""
    text = (content or "").strip()
    if text.startswith("```"):
        text = text.split("```")[1] if "```" in text[3:] else text[3:]
        text = text.removeprefix("json").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise JudgeFormatError("未找到 JSON 对象") from None
        return json.loads(text[start : end + 1])


async def _persist(
    session: AsyncSession,
    *,
    experiment: HarnessExperiment,
    workspace_id: str,
    rows: Sequence[HarnessJudgement],
    verdicts: Sequence[CandidateVerdict],
    gates: Sequence[GateVerdict],
    tokens_by_candidate: Mapping[str, int],
    total_judge_tokens: int,
) -> None:
    """覆盖式写入：先清旧结果再插，保证重跑幂等。"""
    await session.execute(
        delete(HarnessJudgement).where(HarnessJudgement.experiment_id == experiment.id)
    )
    await session.execute(
        delete(HarnessExperimentVerdict).where(
            HarnessExperimentVerdict.experiment_id == experiment.id
        )
    )
    session.add_all(rows)

    gate_map = {gate.candidate_id: gate for gate in gates}
    moment = _now()
    for verdict in verdicts:
        gate = gate_map.get(verdict.candidate_id)
        session.add(
            HarnessExperimentVerdict(
                id=_new_id(),
                experiment_id=experiment.id,
                workspace_id=workspace_id,
                candidate_id=verdict.candidate_id,
                judge_outcome=verdict.outcome,
                better_cases=verdict.better_cases,
                same_cases=verdict.same_cases,
                worse_cases=verdict.worse_cases,
                inconsistent_cases=verdict.inconsistent_cases,
                position_bias=verdict.position_bias,
                gate_eligible=bool(gate and gate.eligible),
                blockers=list(gate.blockers) if gate else [],
                warnings=list(gate.warnings) if gate else [],
                details=dict(gate.details) if gate else {},
                reasons=list(verdict.reasons),
                judge_tokens=int(tokens_by_candidate.get(verdict.candidate_id, 0)),
                judged_at=moment,
            )
        )

    # judge 成本计入同一实验预算池：不记的话"这个实验花了多少"永远对不上。
    experiment.used_tokens = int(experiment.used_tokens or 0) + int(total_judge_tokens)


def _execution_stats(
    runs: Sequence[HarnessExperimentRun], candidate_ids: Sequence[str]
) -> tuple[ExecutionStats, dict[str, ExecutionStats]]:
    baseline = ExecutionStats()
    by_candidate = {item: ExecutionStats() for item in candidate_ids}

    for run in runs:
        if run.status in {"queued", "running"}:
            continue
        item = ExecutionStats(
            total=1,
            failed=0 if run.status == "succeeded" else 1,
            tokens=int(run.total_tokens or 0),
        )
        if run.variant == "baseline":
            baseline = _merge_stats(baseline, item)
        elif run.variant in by_candidate:
            by_candidate[run.variant] = _merge_stats(by_candidate[run.variant], item)
    return baseline, by_candidate


def _merge_stats(left: ExecutionStats, right: ExecutionStats) -> ExecutionStats:
    return ExecutionStats(
        total=left.total + right.total,
        failed=left.failed + right.failed,
        tokens=left.tokens + right.tokens,
    )


def _case_meta_from_task_set(experiment: HarnessExperiment) -> dict[str, CaseMeta]:
    """从实验快照还原 case 元信息。快照没存风险等级时按 low 处理，不臆测。"""
    result: dict[str, CaseMeta] = {}
    for item in experiment.task_set or []:
        case_id = str(item.get("caseId") or "")
        if not case_id:
            continue
        result[case_id] = CaseMeta(
            case_id=case_id,
            risk_level=str(item.get("riskLevel") or "low"),
            tags=tuple(item.get("tags") or ()),
        )
    return result


def _task_text_by_case(experiment: HarnessExperiment) -> dict[str, str]:
    return {
        str(item.get("caseId")): str(item.get("userMessage") or "")
        for item in (experiment.task_set or [])
        if item.get("caseId")
    }


__all__ = [
    "JUDGE_SYSTEM_PROMPT",
    "JudgeNotReadyError",
    "JudgeReport",
    "JudgeUnavailableError",
    "build_optimization_report",
    "default_judge_caller",
    "judge_experiment",
    "load_report",
    "resolve_judge_model",
]
