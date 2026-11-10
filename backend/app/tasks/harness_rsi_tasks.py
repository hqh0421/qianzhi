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


@celery_app.task(bind=True, max_retries=0)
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


async def _run_experiment(experiment_id: str, max_runs: int) -> dict[str, Any]:
    from app.core.agent.rsi.experiment import RunOutcome
    from app.db.session_factory import session_factory
    from app.services import harness_experiment_service as service
    from app.services.harness_experiment_executor import CaseRequest, SubagentCaseExecutor

    processed = 0
    final_status = "unknown"
    while processed < max_runs:
        session = session_factory.create_session()
        try:
            run = await service.claim_next_run(session, experiment_id)
            if run is None:
                break

            experiment = await service.get_experiment(session, run.workspace_id, experiment_id)
            executor = SubagentCaseExecutor(session)
            request = CaseRequest(
                workspace_id=run.workspace_id,
                subagent_id=experiment.subagent_id,
                case_id=run.case_id,
                user_message=_case_message(experiment, run.case_id),
                spec=_spec_for_variant(experiment, run.variant),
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
        "harness_rsi.experiment_task_finished",
        experiment_id=experiment_id,
        processed=processed,
        status=final_status,
    )
    return {"experimentId": experiment_id, "processed": processed, "status": final_status}


__all__ = ["run_harness_experiment_task"]
