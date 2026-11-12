"""RSI 实验服务：建实验、领取 run、回写结果、取消、进度（FR-5/FR-6/FR-7）。

事务边界在这层：状态迁移与计费一律在 commit 前完成，Celery 只负责驱动。
所有状态判定委托 `rsi.experiment` 的纯函数，服务层不重复实现规则。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.rsi.experiment import (
    EXPERIMENT_RUNNING,
    RUN_QUEUED,
    RUN_RUNNING,
    CaseSpec,
    ExperimentPlan,
    ExperimentStateError,
    RunOutcome,
    apply_cancel,
    apply_run_result,
    build_plan,
    summarize_progress,
)
from app.libs.logging import get_logger
from app.models.harness_experiment import HarnessExperiment, HarnessExperimentRun
from app.services import identity_service

logger = get_logger("services.harness_experiment")

AUDIT_RESOURCE_TYPE = "harness_experiment"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _new_id() -> str:
    from uuid import uuid4

    return uuid4().hex[:24]


async def create_experiment(
    session: AsyncSession,
    *,
    workspace_id: str,
    subagent_id: str,
    cases: Sequence[CaseSpec],
    baseline_spec: dict,
    candidates: Sequence[dict],
    budget_tokens: int,
    actor_id: str | None = None,
    include_holdout: bool = False,
    experiment_id: str | None = None,
    allow_baseline_only: bool = False,
) -> tuple[HarnessExperiment, ExperimentPlan]:
    """建实验并入队全部 run。holdout 默认被剔除（FR-11），剔除结果记在 task_set。

    `experiment_id` 供一键编排指定：候选 ID 由 `experimentId + spec` 派生，
    提案阶段与实验落库必须用同一个 ID，否则"第几轮改了什么"对不上账。
    `allow_baseline_only` 仅 FR-18 编排的基线测量阶段使用（见 build_plan）。
    """

    candidate_ids = [str(item.get("candidateId") or item.get("candidate_id") or "") for item in candidates]
    plan = build_plan(
        cases=cases,
        candidate_ids=candidate_ids,
        budget_tokens=budget_tokens,
        include_holdout=include_holdout,
        allow_baseline_only=allow_baseline_only,
    )
    if not baseline_spec:
        raise ValueError("baselineSpec 不能为空")

    spec_by_candidate = {
        str(item.get("candidateId") or item.get("candidate_id")): item.get("specOverride")
        or item.get("spec_override")
        or {}
        for item in candidates
    }
    experiment = HarnessExperiment(
        id=experiment_id or _new_id(),
        workspace_id=workspace_id,
        subagent_id=subagent_id,
        status="pending",
        task_set=[
            {
                "caseId": case.case_id,
                "split": case.split,
                "userMessage": case.user_message,
                "riskLevel": case.risk_level,
                "tags": list(case.tags),
            }
            for case in plan.cases
        ],
        baseline_spec=baseline_spec,
        candidates=[
            {"candidateId": candidate_id, "specOverride": spec_by_candidate.get(candidate_id) or {}}
            for candidate_id in plan.variants
            if candidate_id != "baseline"
        ],
        budget_tokens=plan.budget_tokens,
        created_by=actor_id,
    )
    session.add(experiment)

    runs = [
        HarnessExperimentRun(
            id=_new_id(),
            experiment_id=experiment.id,
            workspace_id=workspace_id,
            variant=variant,
            case_id=case_id,
            status=RUN_QUEUED,
        )
        for variant, case_id in plan.run_matrix
    ]
    session.add_all(runs)

    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="harness_experiment.create",
        resource_type=AUDIT_RESOURCE_TYPE,
        resource_id=experiment.id,
        metadata={
            "subagentId": subagent_id,
            "variants": len(plan.variants),
            "cases": len(plan.cases),
            "runs": len(runs),
            "budgetTokens": plan.budget_tokens,
            "droppedHoldout": list(plan.dropped_holdout),
        },
    )
    await session.commit()
    logger.info(
        "harness_rsi.experiment_created experiment=%s subagent=%s runs=%d",
        experiment.id,
        subagent_id,
        len(runs),
    )
    return experiment, plan


async def get_experiment(
    session: AsyncSession, workspace_id: str, experiment_id: str
) -> HarnessExperiment:
    stmt = select(HarnessExperiment).where(
        HarnessExperiment.id == experiment_id,
        HarnessExperiment.workspace_id == workspace_id,
    )
    row = (await session.execute(stmt)).scalars().first()
    if row is None:
        raise LookupError("实验不存在或不属于当前工作区")
    return row


async def list_experiments(
    session: AsyncSession, workspace_id: str, *, limit: int = 50
) -> list[HarnessExperiment]:
    stmt = (
        select(HarnessExperiment)
        .where(HarnessExperiment.workspace_id == workspace_id)
        .order_by(HarnessExperiment.created_at.desc())
        .limit(max(1, min(limit, 200)))
    )
    return list((await session.execute(stmt)).scalars().all())


async def list_runs(
    session: AsyncSession, experiment_id: str, *, limit: int = 500
) -> list[HarnessExperimentRun]:
    stmt = (
        select(HarnessExperimentRun)
        .where(HarnessExperimentRun.experiment_id == experiment_id)
        .order_by(HarnessExperimentRun.variant, HarnessExperimentRun.case_id)
        .limit(max(1, min(limit, 2000)))
    )
    return list((await session.execute(stmt)).scalars().all())


async def claim_next_run(
    session: AsyncSession, experiment_id: str, *, now: datetime | None = None
) -> HarnessExperimentRun | None:
    """领取一条排队 run。并发安全靠 SKIP LOCKED，多个 worker 不会抢同一条。"""
    moment = now or _now()
    stmt = (
        select(HarnessExperimentRun)
        .where(
            HarnessExperimentRun.experiment_id == experiment_id,
            HarnessExperimentRun.status == RUN_QUEUED,
        )
        .order_by(HarnessExperimentRun.variant, HarnessExperimentRun.case_id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    run = (await session.execute(stmt)).scalars().first()
    if run is None:
        return None

    run.status = RUN_RUNNING
    run.started_at = moment

    experiment = await get_experiment(session, run.workspace_id, experiment_id)
    if experiment.status == "pending":
        experiment.status = EXPERIMENT_RUNNING
        experiment.started_at = experiment.started_at or moment

    await session.commit()
    return run


async def record_run_result(
    session: AsyncSession,
    run_id: str,
    outcome: RunOutcome,
    *,
    now: datetime | None = None,
) -> str:
    """回写一条 run 的结果并推进实验状态，返回实验当前状态。"""
    moment = now or _now()
    run = (await session.execute(
        select(HarnessExperimentRun).where(HarnessExperimentRun.id == run_id)
    )).scalars().first()
    if run is None:
        raise LookupError("run 不存在")

    experiment = await get_experiment(session, run.workspace_id, run.experiment_id)
    runs = await list_runs(session, experiment.id, limit=2000)

    status = apply_run_result(experiment, run, outcome, now=moment, all_runs=runs)
    await session.commit()
    logger.info(
        "harness_rsi.run_recorded experiment=%s run=%s ok=%s tokens=%s status=%s",
        experiment.id,
        run_id,
        outcome.ok,
        outcome.total_tokens,
        status,
    )
    return status


async def request_cancel(
    session: AsyncSession,
    *,
    workspace_id: str,
    experiment_id: str,
    reason: str = "",
    actor_id: str | None = None,
    now: datetime | None = None,
) -> HarnessExperiment:
    moment = now or _now()
    experiment = await get_experiment(session, workspace_id, experiment_id)
    runs = await list_runs(session, experiment.id, limit=2000)
    if experiment.status not in {EXPERIMENT_RUNNING, "pending"}:
        raise ExperimentStateError(f"实验已结束（{experiment.status}），不能取消")

    queued = [run for run in runs if run.status == RUN_QUEUED]
    running = [run for run in runs if run.status == RUN_RUNNING]
    cancelled = apply_cancel(
        experiment,
        now=moment,
        reason=reason,
        queued_runs=queued,
        running_runs=running,
    )
    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="harness_experiment.cancel",
        resource_type=AUDIT_RESOURCE_TYPE,
        resource_id=experiment.id,
        metadata={"reason": reason[:200], "cancelledRuns": cancelled, "runningRuns": len(running)},
    )
    await session.commit()
    return experiment


async def experiment_progress(
    session: AsyncSession, experiment: HarnessExperiment
) -> dict[str, Any]:
    stmt = (
        select(HarnessExperimentRun.status, func.count())
        .where(HarnessExperimentRun.experiment_id == experiment.id)
        .group_by(HarnessExperimentRun.status)
    )
    counts = {status: int(count) for status, count in (await session.execute(stmt)).all()}
    summary = summarize_progress(
        counts=counts,
        used_tokens=int(experiment.used_tokens or 0),
        budget_tokens=int(experiment.budget_tokens or 0),
    )
    summary["status"] = experiment.status
    summary["cancelRequested"] = experiment.cancel_requested_at is not None
    return summary


__all__ = [
    "AUDIT_RESOURCE_TYPE",
    "claim_next_run",
    "create_experiment",
    "experiment_progress",
    "get_experiment",
    "list_experiments",
    "list_runs",
    "record_run_result",
    "request_cancel",
]
