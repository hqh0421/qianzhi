"""一键优化编排的状态与契约（FR-18）。

客户侧只有一个动作：发起。引擎内部把「取任务集 → 跑基线 → 生成候选 → 跑候选实验
→ 盲评出报告」串成一条链，状态与结论落在本表；实验、判定、发布仍然复用各自服务，
本层不复制任何判定规则。

三条刻意的边界：
1. 任务集只从仓库 `agent-scenarios/{scenario}/evals` 读取，读不到就明确失败，不编造观测。
2. 提案必须基于真实跑出来的基线 run，不能拿"任务集要求"冒充失败轨迹。
3. 发起时就把判定模型固化下来；中途换模型会让同一份报告前后口径不一致。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.rsi.experiment import CaseSpec
from app.core.agent.rsi.proposal import TraceObservation
from app.libs.logging import get_logger
from app.models.harness_experiment import HarnessExperimentRun
from app.models.harness_optimization import (
    PHASE_BASELINE,
    PHASE_CANDIDATES,
    PHASE_COMPLETED,
    PHASE_JUDGE,
    PHASE_PROPOSE,
    STATUS_FAILED,
    STATUS_QUEUED,
    STATUS_RUNNING,
    HarnessOptimization,
)
from app.services import identity_service

logger = get_logger("services.harness_optimization")

REPO_ROOT = Path(__file__).resolve().parents[3]
# 期一只有 research 具备 golden 任务集；其它子代理必须显式登记，不能静默回退到空集
SCENARIO_DIR_BY_SUBAGENT: dict[str, str] = {"research": "research"}
SPLIT_TAGS = frozenset({"train", "validation", "holdout"})
AUDIT_RESOURCE_TYPE = "harness_optimization"

PHASE_LABELS = {
    PHASE_BASELINE: "正在建立基线",
    PHASE_PROPOSE: "正在生成优化候选",
    PHASE_CANDIDATES: "正在对比实验",
    PHASE_JUDGE: "正在评估结论",
    PHASE_COMPLETED: "已完成",
}


class OptimizationUnavailableError(RuntimeError):
    """前置条件不满足（任务集缺失、模型不可用、基线未产出）。"""


class UnknownScenarioError(OptimizationUnavailableError):
    """目标子代理没有登记 golden 任务集。"""


class OptimizationConflictError(OptimizationUnavailableError):
    """已有进行中的优化：防止重复点击把同一套任务集重复烧一遍。"""


def _new_id() -> str:
    from uuid import uuid4

    return uuid4().hex[:24]


def scenario_dir(subagent_id: str) -> Path:
    scenario = SCENARIO_DIR_BY_SUBAGENT.get(subagent_id)
    if not scenario:
        raise UnknownScenarioError(f"子代理 {subagent_id} 尚无 golden 任务集，无法一键优化")
    # 本地开发：场景包在仓库根；生产镜像：backend 内容平铺在 /app，REPO_ROOT
    # 解析为 /，场景包由 Dockerfile 烤在 /app/agent-scenarios。两处取先存在者。
    candidates = (
        REPO_ROOT / "agent-scenarios" / scenario / "evals",
        Path(__file__).resolve().parents[2] / "agent-scenarios" / scenario / "evals",
    )
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[0]


def load_default_cases(subagent_id: str) -> list[CaseSpec]:
    """把仓库 golden 任务集转成实验 CaseSpec，复用明鉴 Dataset 的同一份归约。

    这里走 `build_dataset_items` 而不是自己解析 YAML：rubric 缺失、caseId 重复、
    userMessage 为空等错误由既有归约统一判定，避免出现第二套任务集规则。
    """
    from app.integrations.mingjian.dataset import build_dataset_items, load_task_bundle

    tasks, rubrics = load_task_bundle(scenario_dir(subagent_id))
    items = build_dataset_items(tasks, rubrics)
    cases: list[CaseSpec] = []
    for item in items:
        tags = tuple(str(tag) for tag in (item.get("tags") or []))
        split = next((tag for tag in tags if tag in SPLIT_TAGS), "train")
        cases.append(
            CaseSpec(
                case_id=str(item["caseId"]),
                split=split,
                user_message=str(item["userMessage"]),
                risk_level=str(item.get("riskLevel") or "low"),
                tags=tags,
            )
        )
    if not cases:
        raise OptimizationUnavailableError("任务集为空，无法发起优化")
    return cases


async def resolve_model_config_id(
    session: AsyncSession, *, workspace_id: str, model_config_id: str = ""
) -> str:
    """确定并固化本次优化使用的真实 LLM。没有真实模型就不发起，不派发注定失败的任务。"""
    from app.services import harness_judge_service

    if model_config_id.strip():
        model = await harness_judge_service.resolve_judge_model(
            session, workspace_id=workspace_id, model_config_id=model_config_id.strip()
        )
        return str(model.id)

    from app.services.model_service import ModelConfigService

    model = await ModelConfigService(session).get_default_config("llm", workspace_id)
    if model is None or model.provider_id == "mock" or not str(model.api_key or "").strip():
        raise OptimizationUnavailableError("未配置可用的默认语言模型，无法发起优化")
    return str(model.id)


async def start_optimization(
    session: AsyncSession,
    *,
    workspace_id: str,
    actor_id: str | None,
    subagent_id: str,
    focus: str,
    budget_tokens: int,
    max_candidates: int,
    judge_model_config_id: str,
) -> HarnessOptimization:
    """建编排记录并写审计。前置校验全部同步完成，失败不落库、不派发。"""
    from app.services.harness_rsi_proposer_service import load_baseline_spec

    cases = load_default_cases(subagent_id)
    load_baseline_spec(subagent_id)

    active = (
        await session.execute(
            select(HarnessOptimization.id).where(
                HarnessOptimization.workspace_id == workspace_id,
                HarnessOptimization.status.in_([STATUS_QUEUED, STATUS_RUNNING]),
            )
        )
    ).scalars().first()
    if active:
        raise OptimizationConflictError(f"已有进行中的优化任务 {active}，请等它结束后再发起")

    row = HarnessOptimization(
        id=_new_id(),
        workspace_id=workspace_id,
        subagent_id=subagent_id,
        status=STATUS_QUEUED,
        phase=PHASE_BASELINE,
        focus=focus.strip(),
        budget_tokens=budget_tokens,
        max_candidates=max_candidates,
        judge_model_config_id=judge_model_config_id,
        created_by=actor_id,
    )
    session.add(row)
    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="harness_optimization.start",
        resource_type=AUDIT_RESOURCE_TYPE,
        resource_id=row.id,
        metadata={
            "subagentId": subagent_id,
            "cases": len(cases),
            "budgetTokens": budget_tokens,
            "maxCandidates": max_candidates,
            "judgeModelConfigId": judge_model_config_id,
        },
    )
    await session.commit()
    logger.info(
        "harness_rsi.optimization_started optimization=%s subagent=%s cases=%d",
        row.id,
        subagent_id,
        len(cases),
    )
    return row


async def get_optimization(
    session: AsyncSession, workspace_id: str, optimization_id: str
) -> HarnessOptimization:
    stmt = select(HarnessOptimization).where(
        HarnessOptimization.id == optimization_id,
        HarnessOptimization.workspace_id == workspace_id,
    )
    row = (await session.execute(stmt)).scalars().first()
    if row is None:
        raise LookupError("优化任务不存在或不属于当前工作区")
    return row


async def list_optimizations(
    session: AsyncSession, workspace_id: str, *, limit: int = 20
) -> list[HarnessOptimization]:
    stmt = (
        select(HarnessOptimization)
        .where(HarnessOptimization.workspace_id == workspace_id)
        .order_by(HarnessOptimization.created_at.desc())
        .limit(max(1, min(limit, 100)))
    )
    return list((await session.execute(stmt)).scalars().all())


async def update_optimization(
    session: AsyncSession, optimization_id: str, **changes: Any
) -> HarnessOptimization:
    """编排任务内部使用：按主键推进阶段/结论，不复制业务判定。"""
    row = (
        await session.execute(
            select(HarnessOptimization).where(HarnessOptimization.id == optimization_id)
        )
    ).scalars().first()
    if row is None:
        raise LookupError("优化任务不存在")
    for key, value in changes.items():
        setattr(row, key, value)
    await session.commit()
    return row


async def observations_from_baseline(
    session: AsyncSession, experiment_id: str
) -> list[TraceObservation]:
    """把真实跑出来的基线 run 转成提案器输入。不成功即 fail，不编造归因素材。

    `skipped`（预算截断）与 queued/running 不是失败样本：预算截断说明单个 run
    的成本超过了阶段预算，混进观察会把「成本口径」误判成「执行器故障」，触发
    失败率过半的熔断（灰度 2026-11-12 实测：1 成功 + 11 skipped 被判 8% 通过率）。
    提案素材只取真实执行到终态的 run。
    """
    from app.core.agent.rsi.experiment import RUN_FAILED, RUN_SUCCEEDED

    executed = {RUN_SUCCEEDED, RUN_FAILED}
    runs = (
        await session.execute(
            select(HarnessExperimentRun).where(
                HarnessExperimentRun.experiment_id == experiment_id,
                HarnessExperimentRun.variant == "baseline",
            )
        )
    ).scalars().all()
    observations = [
        TraceObservation(
            case_id=run.case_id,
            outcome="pass" if run.status == RUN_SUCCEEDED else "fail",
            reason_codes=(f"run_{run.status}",),
            findings=((run.error_message or run.output_excerpt or "")[:200],)
            if (run.error_message or run.output_excerpt)
            else (),
        )
        for run in runs
        if run.status in executed
    ]
    if not observations:
        raise OptimizationUnavailableError("基线实验没有执行记录，无法生成候选")
    return observations


def baseline_health(observations: Sequence[TraceObservation]) -> str:
    """判断基线是否值得继续提案。

    - 没有失败样本：提案器的归因规则要求引用失败 case，硬跑只会全被拒 → 直接给结论。
    - 过半失败：更像模型/执行器故障而非 Agent 质量问题，不能让提案器据此"优化"。
    """
    if not observations:
        return "empty"
    failed = sum(1 for item in observations if item.failed)
    if failed == 0:
        return "no_failures"
    if failed / len(observations) > 0.5:
        return "unhealthy"
    return "healthy"


def no_change_label(*, executed: int, planned: int) -> str:
    """基线无失败样本时的结论摘要。必须带上覆盖率。

    预算截断时只有部分用例真实跑完（灰度 2026-11-12：12 例任务集里 1 例成功、
    11 例因预算截断跳过），此时的「未发现失败样本」字面上没错，但读者会当成
    「12 例全过」。结论要经得起复核，就得把分母和下一步动作一起写出来。
    """
    if planned > 0 and executed < planned:
        return (
            f"基线 {planned} 例中预算内完成 {executed} 例，未发现失败样本；"
            f"其余 {planned - executed} 例因预算截断未执行，可调增预算后重试"
        )
    return f"基线 {executed} 例未发现失败样本，本轮无需优化"


async def collect_report_summary(
    session: AsyncSession, *, workspace_id: str, experiment_id: str
) -> tuple[str, str, list[str]]:
    """从已落库的报告里取「结论 + 可采纳候选」，面板不需要自己重算判定。"""
    from app.services import harness_judge_service

    report = await harness_judge_service.build_optimization_report(
        session, workspace_id=workspace_id, experiment_id=experiment_id
    )
    eligible = [item.candidate_id for item in report.candidates if item.gate_eligible]
    return report.recommendation, report.recommendation_label, eligible


async def _experiment_fraction(
    session: AsyncSession, experiment_id: str | None, workspace_id: str
) -> tuple[float, dict[str, Any]]:
    from app.services import harness_experiment_service

    if not experiment_id:
        return 0.0, {}
    try:
        experiment = await harness_experiment_service.get_experiment(
            session, workspace_id, experiment_id
        )
    except LookupError:
        return 0.0, {}
    progress = await harness_experiment_service.experiment_progress(session, experiment)
    total = int(progress.get("total") or 0)
    finished = int(progress.get("finished") or 0)
    return (finished / total if total else 0.0), progress


async def build_detail(session: AsyncSession, row: HarnessOptimization) -> dict[str, Any]:
    """组装前端唯一需要的一次轮询结果：阶段、百分比、结论、可采纳候选。"""
    baseline_fraction, baseline_progress = await _experiment_fraction(
        session, row.baseline_experiment_id, row.workspace_id
    )
    candidate_fraction, candidate_progress = await _experiment_fraction(
        session, row.candidate_experiment_id, row.workspace_id
    )
    if row.phase == PHASE_COMPLETED or row.status == STATUS_FAILED:
        percent = 100
    elif row.phase == PHASE_BASELINE:
        percent = round(5 + baseline_fraction * 28)
    elif row.phase == PHASE_PROPOSE:
        percent = 38
    elif row.phase == PHASE_CANDIDATES:
        percent = round(45 + candidate_fraction * 42)
    else:
        percent = 92
    return {
        "id": row.id,
        "subagent_id": row.subagent_id,
        "status": row.status,
        "phase": row.phase,
        "focus": row.focus,
        "budget_tokens": row.budget_tokens,
        "baseline_experiment_id": row.baseline_experiment_id,
        "candidate_experiment_id": row.candidate_experiment_id,
        "progress": {
            "percent": min(100, max(0, percent)),
            "stage": row.phase,
            "stageLabel": PHASE_LABELS.get(row.phase, row.phase),
            "baseline": baseline_progress,
            "candidates": candidate_progress,
        },
        "recommendation": row.recommendation,
        "recommendation_label": row.recommendation_label,
        "eligible_candidate_ids": list(row.eligible_candidate_ids or []),
        "error_code": row.error_code,
        "error_message": row.error_message,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


__all__ = [
    "OptimizationConflictError",
    "OptimizationUnavailableError",
    "UnknownScenarioError",
    "baseline_health",
    "build_detail",
    "collect_report_summary",
    "get_optimization",
    "list_optimizations",
    "load_default_cases",
    "observations_from_baseline",
    "resolve_model_config_id",
    "start_optimization",
    "update_optimization",
]
