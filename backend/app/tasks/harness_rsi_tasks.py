"""RSI 实验执行任务（FR-6）。

一个 Celery 任务驱动整场实验：逐条领取 run → 调执行器 → 回写结果，
每轮都重新读实验状态，因此取消与预算超限能在下一个 run 之前生效。
任务本身不做重试：一条 run 失败就如实记为 failed，交给人在报告里判断，
避免用重试把"模型不稳定"粉饰成"系统抖动"。
"""

from __future__ import annotations

import asyncio
from typing import Any

from app.libs.logging import get_logger
from app.tasks import celery_app

logger = get_logger("tasks.harness_rsi")

DEFAULT_MAX_RUNS_PER_TASK = 200


# FR-18/实验编排用真实模型串行跑几十个 run（基线 12 + 候选含基线重跑 24 + 盲评），
# 分钟级每 run，全局限时（soft 240s/hard 300s）是知识任务的口径，套在编排任务上
# 会在第一轮基线中途被打断（灰度 2026-11-12 实测 SoftTimeLimitExceeded）。
# 真正的经济上限是 budget_tokens；这里的时限只是防泄漏的保险丝。
_HARNESS_TASK_SOFT_TIME_LIMIT = 14400  # 4 小时
_HARNESS_TASK_TIME_LIMIT = 16200  # 4.5 小时


@celery_app.task(
    bind=True,
    max_retries=0,
    soft_time_limit=_HARNESS_TASK_SOFT_TIME_LIMIT,
    time_limit=_HARNESS_TASK_TIME_LIMIT,
)
def run_harness_experiment_task(self, experiment_id: str, max_runs: int | None = None) -> dict[str, Any]:
    """驱动一场实验。返回处理条数与实验最终状态，便于运维核对。"""
    return asyncio.run(_run_experiment(experiment_id, max_runs or DEFAULT_MAX_RUNS_PER_TASK))


def _case_message(experiment, case_id: str) -> str:
    for item in experiment.task_set or []:
        if isinstance(item, dict) and item.get("caseId") == case_id:
            return str(item.get("userMessage") or "")
    return ""


def _spec_for_variant(experiment, variant: str) -> dict:
    if variant == "baseline":
        return dict(experiment.baseline_spec or {})
    for item in experiment.candidates or []:
        if isinstance(item, dict) and item.get("candidateId") == variant:
            return dict(item.get("specOverride") or {})
    return {}


async def _run_experiment(
    experiment_id: str, max_runs: int, executor_factory: Any | None = None
) -> dict[str, Any]:
    from app.core.agent.rsi.experiment import RunOutcome
    from app.db.session_factory import session_factory
    from app.services import harness_experiment_service as service
    from app.services.harness_experiment_executor import CaseRequest, SubagentCaseExecutor

    # worker 没有 API 进程的启动钩子，任务入口自行幂等初始化（灰度 2026-11-12 缺陷）。
    session_factory.ensure_configured()

    processed = 0
    final_status = "unknown"
    while processed < max_runs:
        session = session_factory.create_session()
        try:
            run = await service.claim_next_run(session, experiment_id)
            if run is None:
                break

            experiment = await service.get_experiment(session, run.workspace_id, experiment_id)
            executor = (executor_factory or SubagentCaseExecutor)(session)
            request = CaseRequest(
                workspace_id=run.workspace_id,
                subagent_id=experiment.subagent_id,
                case_id=run.case_id,
                user_message=_case_message(experiment, run.case_id),
                spec=_spec_for_variant(experiment, run.variant),
                actor_user_id=experiment.created_by,
            )
            try:
                outcome = await executor.execute(request)
            except Exception as exc:  # noqa: BLE001 - 执行器异常按单条失败处理
                outcome = RunOutcome(
                    ok=False,
                    error_code="executor_error",
                    error_message=str(exc)[:500],
                )

            final_status = await service.record_run_result(session, run.id, outcome)
            processed += 1
        finally:
            await session.close()

    logger.info(
        "harness_rsi.experiment_task_finished experiment=%s processed=%d status=%s",
        experiment_id,
        processed,
        final_status,
    )
    return {"experimentId": experiment_id, "processed": processed, "status": final_status}


@celery_app.task(
    bind=True,
    max_retries=0,
    soft_time_limit=_HARNESS_TASK_SOFT_TIME_LIMIT,
    time_limit=_HARNESS_TASK_TIME_LIMIT,
)
def run_harness_optimization_task(self, optimization_id: str) -> dict[str, Any]:
    """驱动一次一键优化的全部阶段（FR-18）。客户只感知「发起」与「结论」。"""
    return asyncio.run(_run_optimization(optimization_id))


async def _run_optimization(
    optimization_id: str,
    *,
    executor_factory: Any | None = None,
    proposal_provider: Any | None = None,
    judge_caller: Any | None = None,
) -> dict[str, Any]:
    """两阶段闭环：基线实验 → 提案 → 候选实验 → 盲评。

    每阶段都复用既有服务，不在任务里重算判定规则；任何阶段失败都落 failed 并留原因，
    不静默跳过、不把"没判定"包装成"证据不足"的成功结论。
    """
    from uuid import uuid4

    from app.db.session_factory import session_factory

    # worker 没有 API 进程的启动钩子，任务入口自行幂等初始化（灰度 2026-11-12 缺陷）。
    session_factory.ensure_configured()
    from app.models.harness_optimization import (
        PHASE_CANDIDATES,
        PHASE_COMPLETED,
        PHASE_JUDGE,
        PHASE_PROPOSE,
        STATUS_FAILED,
        STATUS_RUNNING,
        STATUS_SUCCEEDED,
    )
    from app.services import harness_experiment_service as experiments
    from app.services import harness_judge_service as judge
    from app.services import harness_optimization_service as optimization
    from app.services import identity_service
    from app.services.harness_rsi_proposer_service import load_baseline_spec, propose_candidates

    session = session_factory.create_session()
    actor_id: str | None = None
    try:
        row = await optimization.update_optimization(
            session, optimization_id, status=STATUS_RUNNING
        )
        workspace_id = row.workspace_id
        subagent_id = row.subagent_id
        actor_id = row.created_by
        cases = optimization.load_default_cases(subagent_id)
        baseline_spec = load_baseline_spec(subagent_id)
        # 总预算硬上限覆盖两阶段：基线三分之一，候选实验三分之二
        baseline_budget = max(1, int(row.budget_tokens) // 3)
        candidate_budget = max(1, int(row.budget_tokens) - baseline_budget)

        # ① 基线：提案必须基于真实跑出来的 run，不能拿任务要求冒充失败轨迹
        baseline, baseline_plan = await experiments.create_experiment(
            session,
            workspace_id=workspace_id,
            subagent_id=subagent_id,
            cases=cases,
            baseline_spec=baseline_spec,
            candidates=[],
            budget_tokens=baseline_budget,
            actor_id=actor_id,
            allow_baseline_only=True,
        )
        await optimization.update_optimization(
            session, optimization_id, baseline_experiment_id=baseline.id
        )
        await _run_experiment(baseline.id, baseline_plan.total_runs + 1, executor_factory)

        # ② 提案：候选 ID 与最终实验 ID 必须同源，否则对账会断
        await optimization.update_optimization(session, optimization_id, phase=PHASE_PROPOSE)
        observations = await optimization.observations_from_baseline(session, baseline.id)
        health = optimization.baseline_health(observations)
        if health == "no_failures":
            # 没有失败样本时提案器的归因规则必然全拒；如实给结论，不硬造候选烧预算。
            # 文案带上覆盖率：预算截断时只有部分用例真实跑完，只说「未发现失败样本」
            # 会让读者当成全部跑过（灰度 2026-11-12 实际是 1/12）。
            await optimization.update_optimization(
                session,
                optimization_id,
                status=STATUS_SUCCEEDED,
                phase=PHASE_COMPLETED,
                recommendation="no_change",
                recommendation_label=optimization.no_change_label(
                    executed=len(observations), planned=baseline_plan.total_runs
                ),
                eligible_candidate_ids=[],
            )
            logger.info("harness_rsi.optimization_no_change optimization=%s", optimization_id)
            return {
                "optimizationId": optimization_id,
                "status": STATUS_SUCCEEDED,
                "recommendation": "no_change",
                "eligibleCandidates": 0,
            }
        if health != "healthy":
            raise optimization.OptimizationUnavailableError(
                "基线没有执行记录，无法生成候选"
                if health == "empty"
                else "基线执行失败率过半，疑似模型或执行器故障，本轮不生成候选"
            )

        candidate_experiment_id = uuid4().hex[:24]
        proposal = await propose_candidates(
            session,
            workspace_id=workspace_id,
            subagent_id=subagent_id,
            experiment_id=candidate_experiment_id,
            observations=observations,
            focus=row.focus,
            max_candidates=int(row.max_candidates),
            provider=proposal_provider,
            baseline_spec=baseline_spec,
        )
        accepted = list(proposal.outcome.candidates)
        if not accepted:
            raise optimization.OptimizationUnavailableError("提案器未产出通过冻结边界的候选")
        candidates = [
            {"candidateId": item.candidate_id, "specOverride": item.spec_override}
            for item in accepted
        ]

        # ③ 候选实验：与基线同一套任务集、同一预算口径
        experiment, candidate_plan = await experiments.create_experiment(
            session,
            workspace_id=workspace_id,
            subagent_id=subagent_id,
            cases=cases,
            baseline_spec=baseline_spec,
            candidates=candidates,
            budget_tokens=candidate_budget,
            actor_id=actor_id,
            experiment_id=candidate_experiment_id,
        )
        await optimization.update_optimization(
            session,
            optimization_id,
            candidate_experiment_id=experiment.id,
            phase=PHASE_CANDIDATES,
        )
        await _run_experiment(experiment.id, candidate_plan.total_runs + 1, executor_factory)

        # ④ 盲评与报告：模型在发起时已固化，不由任务临时挑
        await optimization.update_optimization(session, optimization_id, phase=PHASE_JUDGE)
        judge_model = await judge.resolve_judge_model(
            session, workspace_id=workspace_id, model_config_id=row.judge_model_config_id
        )
        await judge.judge_experiment(
            session,
            workspace_id=workspace_id,
            experiment_id=experiment.id,
            judge_model=judge_model,
            judge_caller=judge_caller,
            actor_id=actor_id,
        )
        recommendation, label, eligible = await optimization.collect_report_summary(
            session, workspace_id=workspace_id, experiment_id=experiment.id
        )
        await optimization.update_optimization(
            session,
            optimization_id,
            status=STATUS_SUCCEEDED,
            phase=PHASE_COMPLETED,
            recommendation=recommendation,
            recommendation_label=label,
            eligible_candidate_ids=eligible,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=workspace_id,
            actor_id=actor_id,
            action="harness_optimization.complete",
            resource_type="harness_optimization",
            resource_id=optimization_id,
            metadata={
                "subagentId": subagent_id,
                "candidateExperimentId": experiment.id,
                "recommendation": recommendation,
                "eligibleCandidates": len(eligible),
            },
        )
        await session.commit()
        logger.info(
            "harness_rsi.optimization_finished optimization=%s recommendation=%s eligible=%d",
            optimization_id,
            recommendation,
            len(eligible),
        )
        return {
            "optimizationId": optimization_id,
            "status": STATUS_SUCCEEDED,
            "recommendation": recommendation,
            "eligibleCandidates": len(eligible),
        }
    except Exception as exc:  # noqa: BLE001 - 编排任一阶段失败都要落可查原因
        # 先回滚可能已处于失败状态的事务，再单独提交一条失败状态；状态本身即留痕，
        # 不再写第二条审计，避免审计写入失败把原因一起回滚掉。
        await session.rollback()
        try:
            await optimization.update_optimization(
                session,
                optimization_id,
                status=STATUS_FAILED,
                error_code=type(exc).__name__[:64],
                error_message=str(exc)[:500],
            )
        except Exception:  # noqa: BLE001 - 二次失败不能掩盖原始错误
            logger.exception("harness_rsi.optimization_failure_record_error")
        logger.warning(
            "harness_rsi.optimization_failed optimization=%s error_type=%s error=%s",
            optimization_id,
            type(exc).__name__,
            str(exc)[:200],
        )
        return {
            "optimizationId": optimization_id,
            "status": STATUS_FAILED,
            "error": str(exc)[:500],
        }
    finally:
        await session.close()


__all__ = ["run_harness_experiment_task", "run_harness_optimization_task"]
