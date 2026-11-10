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
from app.schemas.harness_rsi_proposal import (
    HarnessProposalRequest,
    HarnessProposalResponse,
    ProposalFieldDeltaSchema,
    ProposalRationaleSchema,
    ProposalRejectionSchema,
    ProposedCandidateSchema,
)
from app.services.harness_candidate_binding_service import (
    CandidateBindingConflictError,
    CandidateSpecRejectedError,
    create_bindings,
    invalidate_bindings,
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
