"""一次性驱动：补跑优化任务 ④ 阶段（盲评→报告→终态落库）。

背景：小米轮优化任务在候选阶段末尾被旧 100 分钟软限打断（限额已修至 4h），
候选实验 8af6fa5c 已由 run_harness_experiment_task 续跑至 succeeded。本脚本
复刻 run_harness_optimization_task 的 ④ 阶段调用，把优化行落到终态。
在 backend 容器内执行：uv run python /tmp/judge_driver_20261113.py
"""
import asyncio
import sys


async def main() -> None:
    optimization_id = "c7c77e398dba4c298c7d5248"
    experiment_id = "8af6fa5cfbe944b78b8160ed"

    from uuid import uuid4

    from app.db.session_factory import configure, session_factory
    from app.models.harness_optimization import (
        PHASE_COMPLETED,
        PHASE_JUDGE,
        STATUS_FAILED,
        STATUS_RUNNING,
        STATUS_SUCCEEDED,
    )
    from app.services import harness_judge_service as judge
    from app.services import harness_optimization_service as optimization

    configure()
    session = session_factory.create_session()
    try:
        row = await optimization.update_optimization(session, optimization_id, phase=PHASE_JUDGE)
        workspace_id = row.workspace_id
        actor_id = row.created_by

        judge_model = await judge.resolve_judge_model(
            session, workspace_id=workspace_id, model_config_id=row.judge_model_config_id
        )
        print("judge model:", judge_model.model, "| provider:", judge_model.provider_id)
        await optimization.update_optimization(session, optimization_id, status=STATUS_RUNNING)

        await judge.judge_experiment(
            session,
            workspace_id=workspace_id,
            experiment_id=experiment_id,
            judge_model=judge_model,
            judge_caller=None,
            actor_id=actor_id,
        )
        print("judge done")

        recommendation, label, eligible = await optimization.collect_report_summary(
            session, workspace_id=workspace_id, experiment_id=experiment_id
        )
        row = await optimization.update_optimization(
            session,
            optimization_id,
            status=STATUS_SUCCEEDED,
            phase=PHASE_COMPLETED,
            recommendation=recommendation,
            recommendation_label=label,
            eligible_candidate_ids=eligible,
        )
        await session.commit()
        print("FINAL:", row.status, row.phase, "| recommendation:", recommendation, "| label:", label)
        print("eligible:", eligible)
    except Exception as exc:
        await session.rollback()
        await optimization.update_optimization(
            session,
            optimization_id,
            status=STATUS_FAILED,
            error_code="judge_driver_error",
            error_message=str(exc)[:400],
        )
        await session.commit()
        print("FAILED:", type(exc).__name__, str(exc)[:300])
        sys.exit(1)
    finally:
        await session.close()


asyncio.run(main())
