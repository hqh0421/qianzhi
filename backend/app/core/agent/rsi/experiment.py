"""RSI 实验编排的确定性内核（FR-5/FR-6/FR-7/FR-11）。

实验 = 基线 × 候选在固定任务集上跑一遍。这一层只管"怎么算对"：
任务集切分、run 矩阵、状态迁移、预算硬上限、取消语义、进度汇总。
不碰数据库、不碰模型、不发任务——执行由 Celery 驱动，执行器可注入。

几个必须写死的口径：

1. **holdout 不进迭代**（FR-11）。`build_plan` 默认丢弃 holdout case，
   想跑必须显式 `include_holdout=True`，且只有终局评估该这么用。
2. **预算按 token 硬上限**，不是估算（FR-6）。一旦 used >= budget，
   剩余排队 run 全部标记 `skipped/budget_exhausted`，不静默继续烧钱。
3. **取消是协作式的**：已经在跑的 run 不打断，只拒绝后续 run；
   取消后实验只在所有 run 落终态时才算结束，避免"显示已取消但还在写数据"。
4. **状态迁移用白名单**。非法迁移抛错而不是静默接受，避免终态被改回。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Mapping, Sequence

EXPERIMENT_PENDING = "pending"
EXPERIMENT_RUNNING = "running"
EXPERIMENT_SUCCEEDED = "succeeded"
EXPERIMENT_FAILED = "failed"
EXPERIMENT_CANCELLED = "cancelled"

RUN_QUEUED = "queued"
RUN_RUNNING = "running"
RUN_SUCCEEDED = "succeeded"
RUN_FAILED = "failed"
RUN_SKIPPED = "skipped"
RUN_CANCELLED = "cancelled"

VARIANT_BASELINE = "baseline"

HOLDOUT_SPLIT = "holdout"
ALLOWED_SPLITS = frozenset({"train", "validation", HOLDOUT_SPLIT})

TERMINAL_EXPERIMENT_STATUSES = frozenset(
    {EXPERIMENT_SUCCEEDED, EXPERIMENT_FAILED, EXPERIMENT_CANCELLED}
)
TERMINAL_RUN_STATUSES = frozenset({RUN_SUCCEEDED, RUN_FAILED, RUN_SKIPPED, RUN_CANCELLED})

EXPERIMENT_TRANSITIONS: dict[str, frozenset[str]] = {
    EXPERIMENT_PENDING: frozenset({EXPERIMENT_RUNNING, EXPERIMENT_CANCELLED, EXPERIMENT_FAILED}),
    EXPERIMENT_RUNNING: frozenset({EXPERIMENT_SUCCEEDED, EXPERIMENT_FAILED, EXPERIMENT_CANCELLED}),
    EXPERIMENT_SUCCEEDED: frozenset(),
    EXPERIMENT_FAILED: frozenset(),
    EXPERIMENT_CANCELLED: frozenset(),
}

RUN_TRANSITIONS: dict[str, frozenset[str]] = {
    RUN_QUEUED: frozenset({RUN_RUNNING, RUN_SKIPPED, RUN_CANCELLED}),
    RUN_RUNNING: frozenset({RUN_SUCCEEDED, RUN_FAILED, RUN_CANCELLED}),
    RUN_SUCCEEDED: frozenset(),
    RUN_FAILED: frozenset(),
    RUN_SKIPPED: frozenset(),
    RUN_CANCELLED: frozenset(),
}

SKIP_REASON_BUDGET = "budget_exhausted"
SKIP_REASON_CANCELLED = "cancelled"

MAX_CASES_PER_EXPERIMENT = 200
MAX_CANDIDATES_PER_EXPERIMENT = 6
MAX_BUDGET_TOKENS = 20_000_000
# 一键优化的默认总预算（基线 + 候选两阶段合计），客户不显式指定时生效
DEFAULT_BUDGET_TOKENS = 200_000


class ExperimentStateError(ValueError):
    """非法状态迁移。"""


class ExperimentPlanError(ValueError):
    """实验计划不合法（切分、预算、候选等）。"""


@dataclass(frozen=True)
class CaseSpec:
    """一条实验任务。user_message 供执行器使用，空表示由执行器按 case_id 自取。

    `risk_level`/`tags` 随快照存下来，是因为门禁（FR-10）要判断"关键场景是否劣化"，
    而这个判断必须在实验结束后仍可复现——事后回查当前任务集文件会得到不同答案。
    """

    case_id: str
    split: str = "train"
    user_message: str = ""
    risk_level: str = "low"
    tags: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class ExperimentPlan:
    cases: tuple[CaseSpec, ...]
    variants: tuple[str, ...]
    budget_tokens: int
    dropped_holdout: tuple[str, ...] = field(default_factory=tuple)

    @property
    def run_matrix(self) -> tuple[tuple[str, str], ...]:
        """(variant, caseId) 全组合，供建 run 行使用。"""
        return tuple((variant, case.case_id) for variant in self.variants for case in self.cases)

    @property
    def total_runs(self) -> int:
        return len(self.run_matrix)


@dataclass(frozen=True)
class RunOutcome:
    """一条 run 的执行结果。执行器只负责如实上报，判定在状态机里。"""

    ok: bool
    input_tokens: int = 0
    output_tokens: int = 0
    output_excerpt: str = ""
    error_code: str = ""
    error_message: str = ""

    @property
    def total_tokens(self) -> int:
        return max(0, self.input_tokens) + max(0, self.output_tokens)


def can_transition(status: str, target: str) -> bool:
    return target in EXPERIMENT_TRANSITIONS.get(status, frozenset())


def assert_experiment_transition(current: str, target: str) -> None:
    if not can_transition(current, target):
        raise ExperimentStateError(f"实验状态不允许 {current} → {target}")


def can_transition_run(status: str, target: str) -> bool:
    return target in RUN_TRANSITIONS.get(status, frozenset())


def assert_run_transition(current: str, target: str) -> None:
    if not can_transition_run(current, target):
        raise ExperimentStateError(f"run 状态不允许 {current} → {target}")


def build_plan(
    *,
    cases: Sequence[CaseSpec],
    candidate_ids: Sequence[str],
    budget_tokens: int,
    include_holdout: bool = False,
    allow_baseline_only: bool = False,
) -> ExperimentPlan:
    """`allow_baseline_only` 供 FR-18 一键编排的基线测量阶段使用：该阶段语义是
    「把基线跑出真实轨迹供提案归因」，不是对比实验；对比实验路径（含公开 API）
    默认仍强制 ≥1 候选，本参数不许从外部请求面透传。
    """
    if budget_tokens <= 0:
        raise ExperimentPlanError("budgetTokens 必须为正数：没有预算上限的实验不允许启动")
    if budget_tokens > MAX_BUDGET_TOKENS:
        raise ExperimentPlanError(f"budgetTokens 超过单实验上限 {MAX_BUDGET_TOKENS}")

    unique_candidates: list[str] = []
    for item in candidate_ids:
        candidate_id = (item or "").strip()
        if not candidate_id:
            raise ExperimentPlanError("候选 ID 不能为空")
        if candidate_id == VARIANT_BASELINE:
            raise ExperimentPlanError("candidateIds 不能包含保留名 baseline")
        if candidate_id not in unique_candidates:
            unique_candidates.append(candidate_id)
    if not unique_candidates and not allow_baseline_only:
        raise ExperimentPlanError("至少需要 1 个候选：只有基线的实验不构成对比")
    if len(unique_candidates) > MAX_CANDIDATES_PER_EXPERIMENT:
        raise ExperimentPlanError(f"候选数超过单实验上限 {MAX_CANDIDATES_PER_EXPERIMENT}")

    kept: list[CaseSpec] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for case in cases:
        case_id = (case.case_id or "").strip()
        if not case_id:
            raise ExperimentPlanError("caseId 不能为空")
        if case_id in seen:
            raise ExperimentPlanError(f"caseId 重复：{case_id}")
        seen.add(case_id)
        if case.split not in ALLOWED_SPLITS:
            raise ExperimentPlanError(f"未知分集：{case.split}（只支持 train/validation/holdout）")
        if case.split == HOLDOUT_SPLIT and not include_holdout:
            dropped.append(case_id)
            continue
        kept.append(
            CaseSpec(
                case_id=case_id,
                split=case.split,
                user_message=case.user_message,
                risk_level=case.risk_level,
                tags=tuple(case.tags),
            )
        )
    if not kept:
        raise ExperimentPlanError("任务集为空：至少需要 1 条可执行 case")
    if len(kept) > MAX_CASES_PER_EXPERIMENT:
        raise ExperimentPlanError(f"case 数超过单实验上限 {MAX_CASES_PER_EXPERIMENT}")

    return ExperimentPlan(
        cases=tuple(kept),
        variants=(VARIANT_BASELINE, *unique_candidates),
        budget_tokens=budget_tokens,
        dropped_holdout=tuple(dropped),
    )


def budget_reached(used_tokens: int, budget_tokens: int) -> bool:
    return used_tokens >= budget_tokens


def apply_run_result(
    experiment: Any,
    run: Any,
    outcome: RunOutcome,
    *,
    now: datetime,
    all_runs: Sequence[Any] = (),
) -> str:
    """把一条 run 的结果写回实验，并在需要时收尾。

    只接受处于 running 的 run：结果必须对应已领取的执行，防止重复上报把
    已落终态的 run 再改一遍。返回实验当前状态，调用方负责 commit。
    """
    if run.status != RUN_RUNNING:
        raise ExperimentStateError(f"只能回写 running 的 run，当前 {run.status}")

    queued_runs = [item for item in all_runs if item.status == RUN_QUEUED]
    run.status = RUN_SUCCEEDED if outcome.ok else RUN_FAILED
    run.input_tokens = max(0, outcome.input_tokens)
    run.output_tokens = max(0, outcome.output_tokens)
    run.total_tokens = outcome.total_tokens
    run.output_excerpt = outcome.output_excerpt[:4000]
    run.error_code = outcome.error_code[:64]
    run.error_message = outcome.error_message[:500]
    run.finished_at = now

    experiment.used_tokens = int(experiment.used_tokens or 0) + outcome.total_tokens

    if experiment.cancel_requested_at is not None:
        _skip_runs(queued_runs, RUN_CANCELLED, SKIP_REASON_CANCELLED, now)
    elif budget_reached(int(experiment.used_tokens or 0), int(experiment.budget_tokens or 0)):
        _skip_runs(queued_runs, RUN_SKIPPED, SKIP_REASON_BUDGET, now)

    return _finalize_if_done(experiment, all_runs, now=now)


def apply_cancel(
    experiment: Any,
    *,
    now: datetime,
    reason: str = "",
    queued_runs: Sequence[Any] = (),
    running_runs: Sequence[Any] = (),
) -> int:
    """协作式取消：排队中的直接取消，运行中的等它自己落终态。返回取消的 run 数。"""
    if experiment.status in TERMINAL_EXPERIMENT_STATUSES:
        raise ExperimentStateError(f"实验已结束（{experiment.status}），不能取消")

    experiment.cancel_requested_at = experiment.cancel_requested_at or now
    experiment.cancel_reason = (reason or "")[:200]
    cancelled = _skip_runs(queued_runs, RUN_CANCELLED, SKIP_REASON_CANCELLED, now)

    if not running_runs:
        assert_experiment_transition(experiment.status, EXPERIMENT_CANCELLED)
        experiment.status = EXPERIMENT_CANCELLED
        experiment.finished_at = now
    return cancelled


def summarize_progress(
    *,
    counts: Mapping[str, int],
    used_tokens: int,
    budget_tokens: int,
) -> dict[str, int]:
    total = sum(counts.values())
    finished = sum(counts.get(status, 0) for status in TERMINAL_RUN_STATUSES)
    return {
        "total": total,
        "finished": finished,
        "queued": counts.get(RUN_QUEUED, 0),
        "running": counts.get(RUN_RUNNING, 0),
        "succeeded": counts.get(RUN_SUCCEEDED, 0),
        "failed": counts.get(RUN_FAILED, 0),
        "skipped": counts.get(RUN_SKIPPED, 0),
        "cancelled": counts.get(RUN_CANCELLED, 0),
        "usedTokens": used_tokens,
        "budgetTokens": budget_tokens,
    }


def _skip_runs(runs: Sequence[Any], status: str, reason: str, now: datetime) -> int:
    count = 0
    for run in runs:
        if run.status != RUN_QUEUED:
            continue
        run.status = status
        run.error_code = reason
        run.finished_at = now
        count += 1
    return count


def _finalize_if_done(experiment: Any, runs: Sequence[Any], *, now: datetime) -> str:
    """只在没有 queued/running 的 run 时收尾；否则保持 running。"""
    pending = [run for run in runs if run.status in {RUN_QUEUED, RUN_RUNNING}]
    if pending:
        if experiment.status == EXPERIMENT_PENDING:
            assert_experiment_transition(experiment.status, EXPERIMENT_RUNNING)
            experiment.status = EXPERIMENT_RUNNING
            experiment.started_at = experiment.started_at or now
        return experiment.status

    failed = any(run.status == RUN_FAILED for run in runs)
    cancelled = experiment.cancel_requested_at is not None
    if cancelled:
        target = EXPERIMENT_CANCELLED
    elif failed:
        target = EXPERIMENT_FAILED
    else:
        target = EXPERIMENT_SUCCEEDED

    assert_experiment_transition(experiment.status, target)
    experiment.status = target
    experiment.finished_at = now
    return target


__all__ = [
    "ALLOWED_SPLITS",
    "EXPERIMENT_FAILED",
    "EXPERIMENT_PENDING",
    "EXPERIMENT_RUNNING",
    "EXPERIMENT_SUCCEEDED",
    "EXPERIMENT_CANCELLED",
    "ExperimentPlan",
    "ExperimentPlanError",
    "ExperimentStateError",
    "CaseSpec",
    "HOLDOUT_SPLIT",
    "MAX_BUDGET_TOKENS",
    "MAX_CANDIDATES_PER_EXPERIMENT",
    "MAX_CASES_PER_EXPERIMENT",
    "RUN_CANCELLED",
    "RUN_FAILED",
    "RUN_QUEUED",
    "RUN_RUNNING",
    "RUN_SKIPPED",
    "RUN_SUCCEEDED",
    "RunOutcome",
    "TERMINAL_EXPERIMENT_STATUSES",
    "TERMINAL_RUN_STATUSES",
    "VARIANT_BASELINE",
    "apply_cancel",
    "apply_run_result",
    "assert_experiment_transition",
    "assert_run_transition",
    "budget_reached",
    "build_plan",
    "can_transition",
    "can_transition_run",
    "summarize_progress",
]
