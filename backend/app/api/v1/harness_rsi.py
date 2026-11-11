"""RSI 候选会话绑定内部管理端点（FR-1/FR-3/FR-20/FR-21）。

只有平台运营角色（`User.is_superuser`）可调用：期内候选绑定等于"给指定会话换一套
Harness 配置"，能力本身具备旁路生产配置的潜力，因此不复用工作区 owner 权限。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select

from app.api.v1.identity import WorkspaceContext, current_workspace_context, require_csrf_token
from app.core.agent.rsi.proposal import ProposalFormatError, TraceObservation
from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.models.harness_candidate_binding import HarnessCandidateBinding
from app.schemas.harness_candidate_binding import (
    CandidateBindingCreateRequest,
    CandidateBindingCreateResponse,
    CandidateBindingInvalidateRequest,
    CandidateBindingInvalidateResponse,
    CandidateBindingSchema,
)
from app.schemas.harness_experiment import (
    ExperimentCreateRequest,
    ExperimentDetailResponse,
    ExperimentRunSchema,
    ExperimentSchema,
)
from app.schemas.harness_optimization import (
    OptimizationDetailResponse,
    OptimizationStartRequest,
    OptimizationStartResponse,
)
from app.schemas.harness_rsi_proposal import (
    HarnessProposalRequest,
    HarnessProposalResponse,
    ProposalFieldDeltaSchema,
    ProposalRationaleSchema,
    ProposalRejectionSchema,
    ProposedCandidateSchema,
)
from app.schemas.harness_verdict import (
    AdoptRequest,
    CandidateVerdictSchema,
    ExperimentReportResponse,
    JudgementSchema,
    JudgeRequest,
    OptimizationReportResponse,
    ReleaseSchema,
    RollbackRequest,
)
from app.services import harness_optimization_service as optimization_service
from app.services.harness_candidate_binding_service import (
    CandidateBindingConflictError,
    CandidateSpecRejectedError,
    create_bindings,
    invalidate_bindings,
)
from app.services.harness_judge_service import JudgeUnavailableError
from app.services.harness_optimization_service import (
    OptimizationConflictError,
    OptimizationUnavailableError,
    UnknownScenarioError,
)
from app.services.harness_rsi_proposer_service import (
    ProposalResult,
    ProposalUnavailableError,
    UnknownSubagentError,
    propose_candidates,
)

logger = get_logger("api.harness_rsi")
router = APIRouter(dependencies=[Depends(current_workspace_context)])


async def require_platform_operator(
    context: WorkspaceContext = Depends(current_workspace_context),
) -> WorkspaceContext:
    user = context.user
    if user is None or not getattr(user, "is_superuser", False):
        raise HTTPException(status_code=403, detail="候选绑定仅限平台运营角色使用")
    return context


def _to_schema(row: HarnessCandidateBinding) -> CandidateBindingSchema:
    return CandidateBindingSchema(
        id=row.id,
        candidate_id=row.candidate_id,
        experiment_id=row.experiment_id,
        subagent_id=row.subagent_id,
        conversation_id=row.conversation_id,
        status=row.status,
        expires_at=row.expires_at,
        created_at=row.created_at,
    )


@router.post("/candidate-bindings", response_model=CandidateBindingCreateResponse, status_code=201)
async def create_candidate_bindings(
    body: CandidateBindingCreateRequest,
    context: WorkspaceContext = Depends(require_platform_operator),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        rows = await create_bindings(
            session,
            workspace_id=context.workspace_id,
            candidate_id=body.candidate_id,
            experiment_id=body.experiment_id,
            subagent_id=body.subagent_id,
            spec_override=body.spec_override,
            conversation_ids=body.conversation_ids,
            expires_at=body.expires_at,
            actor_id=context.user.id if context.user else None,
        )
        return CandidateBindingCreateResponse(bindings=[_to_schema(row) for row in rows])
    except CandidateSpecRejectedError as exc:
        raise HTTPException(status_code=422, detail={"message": str(exc), "violations": exc.violations}) from exc
    except CandidateBindingConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    finally:
        await session.close()


@router.get("/candidate-bindings", response_model=list[CandidateBindingSchema])
async def list_candidate_bindings(
    candidate_id: str | None = Query(default=None, alias="candidateId", max_length=64),
    experiment_id: str | None = Query(default=None, alias="experimentId", max_length=64),
    context: WorkspaceContext = Depends(require_platform_operator),
):
    session = session_factory.create_session()
    try:
        stmt = select(HarnessCandidateBinding).where(
            HarnessCandidateBinding.workspace_id == context.workspace_id
        )
        if candidate_id:
            stmt = stmt.where(HarnessCandidateBinding.candidate_id == candidate_id)
        if experiment_id:
            stmt = stmt.where(HarnessCandidateBinding.experiment_id == experiment_id)
        rows = (await session.execute(stmt.order_by(HarnessCandidateBinding.created_at.desc()))).scalars().all()
        return [_to_schema(row) for row in rows]
    finally:
        await session.close()


@router.post("/candidate-bindings/invalidate", response_model=CandidateBindingInvalidateResponse)
async def invalidate_candidate_bindings(
    body: CandidateBindingInvalidateRequest,
    context: WorkspaceContext = Depends(require_platform_operator),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        count = await invalidate_bindings(
            session,
            workspace_id=context.workspace_id,
            candidate_id=body.candidate_id,
            experiment_id=body.experiment_id,
            reason=body.reason,
            actor_id=context.user.id if context.user else None,
        )
        return CandidateBindingInvalidateResponse(invalidated=count)
    finally:
        await session.close()


@router.delete("/candidate-bindings/{binding_id}", response_model=CandidateBindingInvalidateResponse)
async def delete_candidate_binding(
    binding_id: str,
    reason: str = Query(default="manual", max_length=200),
    context: WorkspaceContext = Depends(require_platform_operator),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        count = await invalidate_bindings(
            session,
            workspace_id=context.workspace_id,
            binding_ids=[binding_id],
            reason=reason or "manual",
            actor_id=context.user.id if context.user else None,
        )
        if count == 0:
            raise HTTPException(status_code=404, detail="绑定不存在或已失效")
        return CandidateBindingInvalidateResponse(invalidated=count)
    finally:
        await session.close()


def _to_proposal_response(result: ProposalResult) -> HarnessProposalResponse:
    candidates = [
        ProposedCandidateSchema(
            candidate_id=item.candidate_id,
            title=item.title,
            spec_override=item.spec_override,
            changed_fields=list(item.changed_fields),
            diff=[
                ProposalFieldDeltaSchema(
                    field=delta.field,
                    before=delta.before,
                    after=delta.after,
                    before_chars=delta.before_chars,
                    after_chars=delta.after_chars,
                    unified_diff=delta.unified_diff,
                )
                for delta in item.diff
            ],
            rationale=[
                ProposalRationaleSchema(field=entry["field"], reason=entry["reason"])
                for entry in item.rationale
            ],
            attribution=item.attribution,
            expected_impact=item.expected_impact,
            fingerprint=item.fingerprint,
            requires_manual_review=item.requires_manual_review,
        )
        for item in result.outcome.candidates
    ]
    rejections = [
        ProposalRejectionSchema(
            title=item.title,
            codes=list(item.codes),
            message=item.message,
            spec_override=item.spec_override,
        )
        for item in result.outcome.rejections
    ]
    return HarnessProposalResponse(
        experiment_id=result.experiment_id,
        subagent_id=result.subagent_id,
        model=result.model,
        candidates=candidates,
        rejections=rejections,
        accepted_count=result.outcome.accepted_count,
        rejected_count=result.outcome.rejected_count,
    )


@router.post("/rsi/proposals", response_model=HarnessProposalResponse)
async def propose_harness_candidates(
    body: HarnessProposalRequest,
    context: WorkspaceContext = Depends(require_platform_operator),
    _csrf: None = Depends(require_csrf_token),
):
    """生成候选提案：模型提想法，代码判定边界、证据与预算。

    不落库：候选进入实验前必须经人工复核（`requiresManualReview`），
    实验与候选的持久化由 Probe 阶段（FR-6）承接。
    """
    session = session_factory.create_session()
    try:
        result = await propose_candidates(
            session,
            workspace_id=context.workspace_id,
            subagent_id=body.subagent_id,
            experiment_id=body.experiment_id,
            observations=[
                TraceObservation(
                    case_id=item.case_id,
                    outcome=item.outcome,
                    reason_codes=tuple(item.reason_codes),
                    findings=tuple(item.findings),
                )
                for item in body.trace_summary
            ],
            history=body.history,
            focus=body.focus,
            max_candidates=body.max_candidates,
            allowed_tool_names=body.allowed_tool_names,
            known_rubric_ids=body.known_rubric_ids,
        )
    except UnknownSubagentError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ProposalUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ProposalFormatError as exc:
        raise HTTPException(
            status_code=502,
            detail={"code": "model_output_invalid", "message": str(exc)},
        ) from exc
    finally:
        await session.close()
    return _to_proposal_response(result)


async def _experiment_detail(session, experiment, *, dispatched: bool = True) -> ExperimentDetailResponse:
    from app.services import harness_experiment_service as experiment_service

    progress = await experiment_service.experiment_progress(session, experiment)
    runs = await experiment_service.list_runs(session, experiment.id, limit=2000)
    return ExperimentDetailResponse(
        experiment=ExperimentSchema.model_validate(experiment),
        progress=progress,
        runs=[ExperimentRunSchema.model_validate(run) for run in runs],
        dispatched=dispatched,
    )


def _dispatch_experiment(experiment_id: str) -> bool:
    """派发到 Celery。失败不吞掉：返回 False，让调用方知道实验并未真正开始。"""
    try:
        from app.tasks.harness_rsi_tasks import run_harness_experiment_task

        run_harness_experiment_task.delay(experiment_id)
        return True
    except Exception as exc:  # noqa: BLE001 - broker 不可用属于可恢复运维问题
        logger.warning(
            "harness_rsi.experiment_dispatch_failed experiment=%s error=%s",
            experiment_id,
            str(exc)[:200],
        )
        return False


@router.post("/rsi/experiments", response_model=ExperimentDetailResponse, status_code=201)
async def create_harness_experiment(
    body: ExperimentCreateRequest,
    context: WorkspaceContext = Depends(require_platform_operator),
    _csrf: None = Depends(require_csrf_token),
):
    from app.core.agent.rsi.experiment import CaseSpec, ExperimentPlanError
    from app.services import harness_experiment_service as experiment_service
    from app.services.harness_rsi_proposer_service import UnknownSubagentError, load_baseline_spec

    session = session_factory.create_session()
    try:
        try:
            baseline_spec = load_baseline_spec(body.subagent_id)
        except UnknownSubagentError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        try:
            experiment, _plan = await experiment_service.create_experiment(
                session,
                workspace_id=context.workspace_id,
                subagent_id=body.subagent_id,
                cases=[
                    CaseSpec(case_id=item.case_id, split=item.split, user_message=item.user_message)
                    for item in body.cases
                ],
                baseline_spec=baseline_spec,
                candidates=[
                    {"candidateId": item.candidate_id, "specOverride": item.spec_override}
                    for item in body.candidates
                ],
                budget_tokens=body.budget_tokens,
                actor_id=context.user.id if context.user else None,
                include_holdout=body.include_holdout,
            )
        except ExperimentPlanError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        dispatched = _dispatch_experiment(experiment.id)
        return await _experiment_detail(session, experiment, dispatched=dispatched)
    finally:
        await session.close()


@router.get("/rsi/experiments", response_model=list[ExperimentSchema])
async def list_harness_experiments(
    limit: int = Query(default=50, ge=1, le=200),
    context: WorkspaceContext = Depends(require_platform_operator),
):
    from app.services import harness_experiment_service as experiment_service

    session = session_factory.create_session()
    try:
        rows = await experiment_service.list_experiments(session, context.workspace_id, limit=limit)
        return [ExperimentSchema.model_validate(row) for row in rows]
    finally:
        await session.close()


@router.get("/rsi/experiments/{experiment_id}", response_model=ExperimentDetailResponse)
async def get_harness_experiment(
    experiment_id: str,
    context: WorkspaceContext = Depends(require_platform_operator),
):
    from app.services import harness_experiment_service as experiment_service

    session = session_factory.create_session()
    try:
        experiment = await experiment_service.get_experiment(
            session, context.workspace_id, experiment_id
        )
        return await _experiment_detail(session, experiment, dispatched=True)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    finally:
        await session.close()


@router.post("/rsi/experiments/{experiment_id}/cancel", response_model=ExperimentDetailResponse)
async def cancel_harness_experiment(
    experiment_id: str,
    reason: str = Query(default="", max_length=200),
    context: WorkspaceContext = Depends(require_platform_operator),
    _csrf: None = Depends(require_csrf_token),
):
    from app.core.agent.rsi.experiment import ExperimentStateError
    from app.services import harness_experiment_service as experiment_service

    session = session_factory.create_session()
    try:
        experiment = await experiment_service.request_cancel(
            session,
            workspace_id=context.workspace_id,
            experiment_id=experiment_id,
            reason=reason,
            actor_id=context.user.id if context.user else None,
        )
        return await _experiment_detail(session, experiment, dispatched=True)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ExperimentStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    finally:
        await session.close()


@router.post("/rsi/experiments/{experiment_id}/judge", response_model=ExperimentReportResponse)
async def judge_harness_experiment(
    experiment_id: str,
    body: JudgeRequest,
    context: WorkspaceContext = Depends(require_platform_operator),
    _csrf: None = Depends(require_csrf_token),
):
    """对已结束的实验跑成对盲评 + 回归门禁（FR-9/FR-10）。

    同步执行：期一任务集规模（≤200 case）下判定耗时可控，异步化会引入"判定任务
    自身失败"的第二类状态，收益不抵复杂度。全部失败时返回 503，不静默降级。
    """
    from app.services import harness_judge_service as judge_service

    session = session_factory.create_session()
    try:
        model = await judge_service.resolve_judge_model(
            session, workspace_id=context.workspace_id, model_config_id=body.model_config_id
        )
        report = await judge_service.judge_experiment(
            session,
            workspace_id=context.workspace_id,
            experiment_id=experiment_id,
            judge_model=model,
            max_cost_ratio=body.max_cost_ratio,
            actor_id=context.user.id if context.user else None,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except judge_service.JudgeNotReadyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except judge_service.JudgeUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    finally:
        await session.close()

    verdicts, judgements = await _load_persisted_report(context.workspace_id, experiment_id)
    return ExperimentReportResponse(
        experiment_id=report.experiment_id,
        recommendation=report.recommendation,
        verdicts=[CandidateVerdictSchema.model_validate(item) for item in verdicts],
        judgements=[JudgementSchema.model_validate(item) for item in judgements],
        judged_pairs=report.judged_pairs,
        failed_pairs=report.failed_pairs,
        judge_tokens=report.judge_tokens,
        skipped={key: list(value) for key, value in report.skipped.items()},
    )


@router.get("/rsi/experiments/{experiment_id}/report", response_model=ExperimentReportResponse)
async def get_harness_experiment_report(
    experiment_id: str,
    context: WorkspaceContext = Depends(require_platform_operator),
):
    """读回已落库的判定结果。未判定时 recommendation 为 `pending`，不报错。"""
    from app.services import harness_experiment_service as experiment_service

    session = session_factory.create_session()
    try:
        await experiment_service.get_experiment(session, context.workspace_id, experiment_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    finally:
        await session.close()

    verdicts, judgements = await _load_persisted_report(context.workspace_id, experiment_id)
    recommendation = "pending"
    if verdicts:
        from app.core.agent.rsi.regression import overall_recommendation

        recommendation = overall_recommendation(_gates_from_rows(verdicts))
    return ExperimentReportResponse(
        experiment_id=experiment_id,
        recommendation=recommendation,
        verdicts=[CandidateVerdictSchema.model_validate(item) for item in verdicts],
        judgements=[JudgementSchema.model_validate(item) for item in judgements],
        judge_tokens=sum(int(item.judge_tokens or 0) for item in verdicts),
    )


@router.get(
    "/rsi/experiments/{experiment_id}/optimization-report",
    response_model=OptimizationReportResponse,
)
async def get_optimization_report(
    experiment_id: str,
    context: WorkspaceContext = Depends(require_platform_operator),
):
    """优化对比报告（FR-12）。未判定时返回"证据不足"而不是 404——
    面板要能展示"还没判定"，这与"实验不存在"是两件事。"""
    from app.services import harness_judge_service as judge_service

    session = session_factory.create_session()
    try:
        report = await judge_service.build_optimization_report(
            session, workspace_id=context.workspace_id, experiment_id=experiment_id
        )
        return OptimizationReportResponse.model_validate(report)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    finally:
        await session.close()


@router.post("/rsi/experiments/{experiment_id}/adopt", response_model=ReleaseSchema, status_code=201)
async def adopt_harness_candidate(
    experiment_id: str,
    body: AdoptRequest,
    context: WorkspaceContext = Depends(require_platform_operator),
    _csrf: None = Depends(require_csrf_token),
):
    """人工采纳（FR-13）。服务端回表校验门禁结论，不信任请求里的任何"已通过"标记。"""
    from app.core.agent.rsi.release import ReleaseRejectedError
    from app.services import harness_release_service as release_service

    session = session_factory.create_session()
    try:
        release = await release_service.adopt_candidate(
            session,
            workspace_id=context.workspace_id,
            experiment_id=experiment_id,
            candidate_id=body.candidate_id,
            note=body.note,
            actor_id=context.user.id if context.user else None,
        )
        return ReleaseSchema.model_validate(release)
    except release_service.ReleaseNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ReleaseRejectedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    finally:
        await session.close()


@router.post("/rsi/subagents/{subagent_id}/rollback", response_model=ReleaseSchema)
async def rollback_harness_release(
    subagent_id: str,
    body: RollbackRequest,
    context: WorkspaceContext = Depends(require_platform_operator),
    _csrf: None = Depends(require_csrf_token),
):
    """一键回滚（FR-13）。不产生新 revision，只切换 active 指针。"""
    from app.core.agent.rsi.release import ReleaseRejectedError
    from app.services import harness_release_service as release_service

    session = session_factory.create_session()
    try:
        return ReleaseSchema.model_validate(
            await release_service.rollback(
                session,
                workspace_id=context.workspace_id,
                subagent_id=subagent_id,
                target_release_id=body.target_release_id or None,
                reason=body.reason,
                actor_id=context.user.id if context.user else None,
            )
        )
    except release_service.ReleaseNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ReleaseRejectedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    finally:
        await session.close()


@router.get("/rsi/subagents/{subagent_id}/releases", response_model=list[ReleaseSchema])
async def list_harness_releases(
    subagent_id: str,
    context: WorkspaceContext = Depends(require_platform_operator),
):
    """发布历史（FR-18 面板的数据源）。按 revision 倒序，最新在前。"""
    from app.services import harness_release_service as release_service

    session = session_factory.create_session()
    try:
        rows = await release_service.list_releases(
            session, workspace_id=context.workspace_id, subagent_id=subagent_id
        )
        return [ReleaseSchema.model_validate(row) for row in rows]
    finally:
        await session.close()


def _dispatch_optimization(optimization_id: str) -> bool:
    """派发编排任务。失败不吞掉：返回 False，并把状态落为失败而不是永远挂着 queued。"""
    try:
        from app.tasks.harness_rsi_tasks import run_harness_optimization_task

        run_harness_optimization_task.delay(optimization_id)
        return True
    except Exception as exc:  # noqa: BLE001 - broker 不可用属于可恢复运维问题
        logger.warning(
            "harness_rsi.optimization_dispatch_failed optimization=%s error=%s",
            optimization_id,
            str(exc)[:200],
        )
        return False


@router.post("/rsi/optimizations", response_model=OptimizationStartResponse, status_code=201)
async def start_harness_optimization(
    body: OptimizationStartRequest,
    context: WorkspaceContext = Depends(require_platform_operator),
    _csrf: None = Depends(require_csrf_token),
):
    """一键优化（FR-18）：客户只传「优化哪个子代理」，其余全部由引擎决定。

    前置校验（任务集、基线定义、真实判定模型）在这里同步做完，避免派发注定失败的任务。
    """
    actor_id = context.user.id if context.user else None
    session = session_factory.create_session()
    try:
        try:
            model_config_id = await optimization_service.resolve_model_config_id(
                session,
                workspace_id=context.workspace_id,
                model_config_id=body.model_config_id,
            )
            row = await optimization_service.start_optimization(
                session,
                workspace_id=context.workspace_id,
                actor_id=actor_id,
                subagent_id=body.subagent_id,
                focus=body.focus,
                budget_tokens=body.budget_tokens,
                max_candidates=body.max_candidates,
                judge_model_config_id=model_config_id,
            )
        except (UnknownScenarioError, UnknownSubagentError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except OptimizationConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except (OptimizationUnavailableError, JudgeUnavailableError) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        dispatched = _dispatch_optimization(row.id)
        if not dispatched:
            await optimization_service.update_optimization(
                session,
                row.id,
                status="failed",
                error_code="dispatch_failed",
                error_message="任务队列不可用，优化未开始，请稍后重试",
            )
        return OptimizationStartResponse(
            id=row.id,
            subagent_id=row.subagent_id,
            status=row.status if dispatched else "failed",
            phase=row.phase,
            dispatched=dispatched,
            message="" if dispatched else "任务队列不可用，优化未开始，请稍后重试",
        )
    finally:
        await session.close()


@router.get("/rsi/optimizations", response_model=list[OptimizationDetailResponse])
async def list_harness_optimizations(
    limit: int = Query(default=10, ge=1, le=50),
    context: WorkspaceContext = Depends(require_platform_operator),
):
    session = session_factory.create_session()
    try:
        rows = await optimization_service.list_optimizations(
            session, context.workspace_id, limit=limit
        )
        return [OptimizationDetailResponse.model_validate(row) for row in rows]
    finally:
        await session.close()


@router.get("/rsi/optimizations/{optimization_id}", response_model=OptimizationDetailResponse)
async def get_harness_optimization(
    optimization_id: str,
    context: WorkspaceContext = Depends(require_platform_operator),
):
    """面板唯一轮询入口：阶段、进度、结论与可采纳候选一次返回。"""
    session = session_factory.create_session()
    try:
        try:
            row = await optimization_service.get_optimization(
                session, context.workspace_id, optimization_id
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        detail = await optimization_service.build_detail(session, row)
        return OptimizationDetailResponse.model_validate(detail)
    finally:
        await session.close()


async def _load_persisted_report(workspace_id: str, experiment_id: str):
    from app.services import harness_judge_service as judge_service

    session = session_factory.create_session()
    try:
        return await judge_service.load_report(
            session, workspace_id=workspace_id, experiment_id=experiment_id
        )
    finally:
        await session.close()


def _gates_from_rows(rows):
    """把落库行还原成门禁结论，只用于重算整体建议，不重新判定。"""
    from app.core.agent.rsi.regression import GateVerdict

    return [
        GateVerdict(
            candidate_id=row.candidate_id,
            eligible=bool(row.gate_eligible),
            blockers=tuple(row.blockers or ()),
            warnings=tuple(row.warnings or ()),
            details=dict(row.details or {}),
            judge_outcome=row.judge_outcome,
        )
        for row in rows
    ]
