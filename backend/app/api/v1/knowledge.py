"""Knowledge base API routes."""

import asyncio
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import select

from app.api.v1.identity import (
    WorkspaceContext,
    current_actor_context,
    current_workspace_context,
    current_workspace_id,
    identity_service,
    require_csrf_token,
    require_workspace_capability,
)
from app.db.session_factory import session_factory
from app.libs.background_tasks import spawn_background_task
from app.libs.logging import get_logger
from app.models.knowledge import DocumentSegment, KnowledgeBase, KnowledgeDocument
from app.schemas.knowledge import (
    CreateKnowledgeBaseRequest,
    CreateManualDocumentRequest,
    DocumentSegmentListResponse,
    DocumentSegmentResponse,
    GraphBuildRequest,
    GraphBuildResponse,
    GraphCandidateDisambiguationResponse,
    GraphCandidateReviewRequest,
    GraphCandidateReviewResponse,
    GraphDisambiguationFeedbackRequest,
    GraphDisambiguationFeedbackResponse,
    GraphDocumentVersionListResponse,
    GraphExtractionCandidateListResponse,
    GraphExtractionRetryRequest,
    GraphExtractionRunRequest,
    GraphExtractionRunResponse,
    GraphGovernanceResponse,
    GraphOrphanRepairRequest,
    GraphOrphanRepairResponse,
    GraphRollbackResponse,
    GraphSearchRequest,
    GraphSearchResponse,
    KnowledgeBaseListResponse,
    KnowledgeBaseResponse,
    KnowledgeBaseStatisticsResponse,
    KnowledgeDocumentListResponse,
    KnowledgeDocumentResponse,
    ProcessRuleResponse,
    QueryLogListResponse,
    QueryLogResponse,
    QueryStatisticsResponse,
    ReindexAllRequest,
    RetrieveRequest,
    RetrieveResponse,
    SegmentationPreviewRequest,
    SegmentationPreviewResponse,
    UpdateDocumentGraphExtractionRequest,
    UpdateKnowledgeBaseRequest,
    UpdateProcessRuleRequest,
    UpdateSegmentRequest,
    UploadDocumentResponse,
)
from app.services.graph_extraction_service import GraphExtractionService
from app.services.graph_service import GraphService, build_hybrid_context
from app.services.agent_trigger_event_service import PLATFORM_EVENT_TYPES
from app.services.knowledge_service import KnowledgeService
from app.services.object_storage_service import ObjectStorageService, build_knowledge_upload_object_name
from app.utils.datetime import format_datetime

logger = get_logger("api.knowledge")
router = APIRouter(dependencies=[Depends(current_workspace_context)])


async def _visible_kb_gate(
    kb_id: str,
    context: WorkspaceContext = Depends(current_workspace_context),
) -> None:
    """04/FR-1/FR-2 门禁：不可见知识库一律按不存在处理（统一 404，不泄露存在性）。

    personal 知识库仅创建者与 Owner/Admin 可见；可见性口径见
    app.core.file_system.visibility（模块 12 §4.2b）。
    """
    actor_id, admin = _kb_actor()
    kb = await service.get_kb(
        kb_id,
        context.workspace_id,
        actor_user_id=actor_id,
        actor_is_owner_admin=admin,
    )
    if kb is None:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    # 12/4.2b ②：管理员查看成员 personal 知识库须留 resource.admin_access 审计
    from app.core.file_system.visibility import admin_viewed

    if actor_id and admin_viewed(kb, user_id=actor_id):
        try:
            async with session_factory.create_session() as session:
                await identity_service.append_audit_log(
                    session,
                    workspace_id=context.workspace_id,
                    actor_id=actor_id,
                    action="resource.admin_access",
                    resource_type="knowledge_base",
                    resource_id=kb.id,
                    metadata={"resource_scope": "personal"},
                )
                await session.commit()
        except Exception:
            logger.exception("Failed to append knowledge admin_access audit: kb=%s", kb.id)


async def _visible_doc_gate(
    doc_id: str,
    context: WorkspaceContext = Depends(current_workspace_context),
) -> None:
    """无 kb_id 路径的文档级同款门禁：文档 → 所属知识库可见性。"""
    doc = await service.get_document(doc_id, context.workspace_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    await _visible_kb_gate(doc.knowledge_base_id, context)


async def _visible_segment_gate(
    segment_id: str,
    context: WorkspaceContext = Depends(current_workspace_context),
) -> None:
    """片段级路由（无 kb_id 路径）的同款门禁：片段 → 所属知识库可见性。"""
    async with session_factory.create_session() as session:
        seg = await session.scalar(
            select(DocumentSegment).where(
                DocumentSegment.id == segment_id,
                DocumentSegment.workspace_id == context.workspace_id,
            )
        )
    if seg is None:
        raise HTTPException(status_code=404, detail="Segment not found")
    await _visible_kb_gate(seg.knowledge_base_id, context)



def _kb_actor() -> tuple[str | None, bool]:
    """当前请求的 (用户 ID, 是否 Owner/Admin)——路由级依赖已确保身份可用。"""
    actor = current_actor_context()
    if actor is None or not actor.user_id:
        return None, False
    return actor.user_id, actor.role in {"owner", "admin"}


DEFAULT_WORKSPACE_ID = current_workspace_id

service = KnowledgeService()
storage_service = ObjectStorageService()
graph_service = GraphService()
graph_extraction_service = GraphExtractionService()


async def _append_resource_audit(
    context: WorkspaceContext,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None,
    metadata: dict | None = None,
) -> None:
    """Record safe knowledge-resource metadata without affecting the primary action."""
    try:
        async with session_factory.create_session() as session:
            await identity_service.append_audit_log(
                session,
                workspace_id=context.workspace_id,
                actor_id=context.user.id if context.user else None,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                metadata=metadata,
            )
            await session.commit()
    except Exception:
        logger.exception("Failed to append knowledge audit event: action=%s resource=%s", action, resource_id)

    # 17/FR-2c：站内事件广播（后台派发，不阻塞主操作；无匹配 Trigger 时零成本）
    if action in PLATFORM_EVENT_TYPES:
        from app.libs.background_tasks import spawn_background_task

        from app.services.agent_trigger_event_service import publish_platform_event

        spawn_background_task(
            publish_platform_event(
                action,
                context.workspace_id,
                payload={"action": action, "resourceId": resource_id, **(metadata or {})},
                summary=action,
            ),
            name="trigger-event",
        )


def _format_datetime(dt) -> str:
    return format_datetime(dt)


def _kb_to_response(kb, document_count: int = 0) -> KnowledgeBaseResponse:
    return KnowledgeBaseResponse(
        id=kb.id,
        workspace_id=kb.workspace_id,
        name=kb.name,
        description=kb.description,
        embedding_model=kb.embedding_model,
        embedding_provider=kb.embedding_provider,
        indexing_technique=kb.indexing_technique,
        parser_id=kb.parser_id or "paddle_ocr",
        retrieval_config=kb.retrieval_config or {},
        graph_extraction_config=kb.graph_extraction_config or {},
        enabled=kb.enabled,
        document_count=document_count,
        created_by=kb.created_by,
        resource_scope=kb.resource_scope or "team",
        created_at=_format_datetime(kb.created_at),
        updated_at=_format_datetime(kb.updated_at),
    )


def _doc_to_response(doc, hit_count: int = 0) -> KnowledgeDocumentResponse:
    return KnowledgeDocumentResponse(
        id=doc.id,
        knowledge_base_id=doc.knowledge_base_id,
        name=doc.name,
        path=doc.path or "",
        source_type=doc.source_type,
        status=doc.status,
        word_count=doc.word_count,
        token_count=doc.token_count,
        error_message=doc.error_message,
        graph_extraction_config=doc.graph_extraction_config or {},
        enabled=doc.enabled,
        hit_count=hit_count,
        created_at=_format_datetime(doc.created_at),
        updated_at=_format_datetime(doc.updated_at),
    )


def _segment_to_response(seg) -> DocumentSegmentResponse:
    return DocumentSegmentResponse(
        id=seg.id,
        document_id=seg.document_id,
        content=seg.content,
        content_type=seg.content_type,
        token_count=seg.token_count,
        keywords=seg.keywords or [],
        hit_count=seg.hit_count,
        enabled=seg.enabled,
        position=seg.position,
        block_type=seg.block_type,
        parent_id=seg.parent_id,
        start_position=seg.start_position,
        created_at=_format_datetime(seg.created_at),
    )


@router.post("", response_model=KnowledgeBaseResponse, dependencies=[Depends(require_workspace_capability("knowledge.edit")), Depends(require_csrf_token)])
async def create_knowledge_base(
    req: CreateKnowledgeBaseRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    try:
        kb = await service.create_kb(DEFAULT_WORKSPACE_ID(), req, created_by=context.user.id if context.user else None)
        await _append_resource_audit(
            context,
            action="knowledge_base.created",
            resource_type="knowledge_base",
            resource_id=kb["id"],
        )
        return KnowledgeBaseResponse(**kb)
    except Exception as e:
        logger.exception("Failed to create knowledge base: %s", str(e))
        raise HTTPException(status_code=500, detail=str(e))


@router.get("", response_model=KnowledgeBaseListResponse, dependencies=[Depends(require_workspace_capability("knowledge.read"))])
async def list_knowledge_bases(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    actor_id, admin = _kb_actor()
    items, total = await service.list_kbs(
        DEFAULT_WORKSPACE_ID(), page, page_size, actor_user_id=actor_id, actor_is_owner_admin=admin
    )
    return KnowledgeBaseListResponse(
        items=[_kb_to_response(item["kb"], document_count=item["document_count"]) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{kb_id}", response_model=KnowledgeBaseResponse, dependencies=[Depends(require_workspace_capability("knowledge.read"))])
async def get_knowledge_base(kb_id: str):
    actor_id, admin = _kb_actor()
    kb = await service.get_kb(
        kb_id,
        DEFAULT_WORKSPACE_ID(),
        actor_user_id=actor_id,
        actor_is_owner_admin=admin,
    )
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return _kb_to_response(kb)


@router.get("/{kb_id}/statistics", response_model=KnowledgeBaseStatisticsResponse, dependencies=[Depends(require_workspace_capability("knowledge.read"))])
async def get_knowledge_base_statistics(kb_id: str):
    """获取知识库统计信息（文档数/片段数/总 token 数等）。"""
    actor_id, admin = _kb_actor()
    kb = await service.get_kb(
        kb_id,
        DEFAULT_WORKSPACE_ID(),
        actor_user_id=actor_id,
        actor_is_owner_admin=admin,
    )
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    stats = await service.get_kb_statistics(kb_id, DEFAULT_WORKSPACE_ID())
    return KnowledgeBaseStatisticsResponse(**stats)


@router.post(
    "/{kb_id}/graph/build",
    response_model=GraphBuildResponse,
    dependencies=[Depends(_visible_kb_gate), Depends(require_workspace_capability("knowledge.edit")), Depends(require_csrf_token)],
)
async def build_graph_rag_p0(
    kb_id: str,
    req: GraphBuildRequest | None = None,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """构建 Graph RAG P0 图谱；仅解析显式 ``主体 -- 关系 --> 客体`` 标记。"""
    async with session_factory.create_session() as session:
        kb = await session.scalar(
            select(KnowledgeBase).where(
                KnowledgeBase.id == kb_id,
                KnowledgeBase.workspace_id == context.workspace_id,
            )
        )
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")
        try:
            result = await graph_service.build_for_knowledge_base(
                session,
                workspace_id=context.workspace_id,
                knowledge_base_id=kb_id,
                document_ids=(req.document_ids if req else ()),
                replace_existing=(req.replace_existing if req else True),
            )
        except Exception as exc:
            await session.rollback()
            await graph_service.reconcile_stale_build_runs(
                session,
                workspace_id=context.workspace_id,
                knowledge_base_id=kb_id,
            )
            failed_run = await graph_service.record_failed_build_run(
                session,
                workspace_id=context.workspace_id,
                knowledge_base_id=kb_id,
                document_ids=(req.document_ids if req else ()),
                error=str(exc),
                failure_stage="scope_validation" if isinstance(exc, ValueError) else "build",
            )
            await session.commit()
            logger.exception("Graph RAG build failed; audit run %s recorded", failed_run["run_id"])
            raise HTTPException(
                status_code=400 if isinstance(exc, ValueError) else 500,
                detail={"message": str(exc)[:500], "runId": failed_run["run_id"]},
            ) from exc
        await session.commit()
    return GraphBuildResponse(**result)



@router.get(
    "/{kb_id}/graph/governance",
    response_model=GraphGovernanceResponse,
    dependencies=[Depends(_visible_kb_gate), Depends(require_workspace_capability("knowledge.read"))],
)
async def get_graph_governance_status(
    kb_id: str,
    stale_after_minutes: int = Query(default=30, ge=1, le=1440, alias="staleAfterMinutes"),
    recent_limit: int = Query(default=10, ge=1, le=50, alias="recentLimit"),
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """Return Graph RAG build health and auditable recent runs."""
    async with session_factory.create_session() as session:
        kb = await session.scalar(
            select(KnowledgeBase).where(
                KnowledgeBase.id == kb_id,
                KnowledgeBase.workspace_id == context.workspace_id,
            )
        )
        if not kb:
            raise HTTPException(status_code=404, detail="Knowledge base not found")
        result = await graph_service.get_governance_status(
            session,
            workspace_id=context.workspace_id,
            knowledge_base_id=kb_id,
            stale_after_minutes=stale_after_minutes,
            recent_limit=recent_limit,
        )
    return GraphGovernanceResponse(**result)


@router.post(
    "/{kb_id}/graph/governance/repair",
    response_model=GraphOrphanRepairResponse,
    dependencies=[
        Depends(_visible_kb_gate),
        Depends(require_workspace_capability("knowledge.edit")),
        Depends(require_csrf_token),
    ],
)
async def repair_graph_orphan_facts(
    kb_id: str,
    req: GraphOrphanRepairRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """Preview or quarantine active graph facts with invalid source bindings."""
    async with session_factory.create_session() as session:
        kb = await session.scalar(
            select(KnowledgeBase).where(
                KnowledgeBase.id == kb_id,
                KnowledgeBase.workspace_id == context.workspace_id,
            )
        )
        if not kb:
            raise HTTPException(status_code=404, detail="Knowledge base not found")
        result = await graph_service.repair_orphan_facts(
            session,
            workspace_id=context.workspace_id,
            knowledge_base_id=kb_id,
            dry_run=req.dry_run,
            limit=req.limit,
            operator_reason=req.operator_reason,
            actor_id=(context.user.id if context.user else ""),
        )
        if not req.dry_run:
            await session.commit()
    return GraphOrphanRepairResponse(**result)

@router.post(
    "/{kb_id}/graph/extraction/run",
    response_model=GraphExtractionRunResponse,
    dependencies=[
        Depends(_visible_kb_gate),
        Depends(require_workspace_capability("knowledge.edit")),
        Depends(require_csrf_token),
    ],
)
async def run_graph_llm_extraction(
    kb_id: str,
    req: GraphExtractionRunRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """Run deny-by-default LLM extraction and persist reviewable candidates only."""
    async with session_factory.create_session() as session:
        try:
            result = await graph_extraction_service.extract_candidates(
                session,
                workspace_id=context.workspace_id,
                knowledge_base_id=kb_id,
                document_ids=req.document_ids,
                actor_id=(context.user.id if context.user else ""),
            )
        except ValueError as exc:
            await session.rollback()
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        await session.commit()
    return GraphExtractionRunResponse(**result)


@router.post(
    "/{kb_id}/graph/extraction/runs/{run_id}/retry",
    response_model=GraphExtractionRunResponse,
    dependencies=[
        Depends(_visible_kb_gate),
        Depends(require_workspace_capability("knowledge.edit")),
        Depends(require_csrf_token),
    ],
)
async def retry_graph_llm_extraction_failures(
    kb_id: str,
    run_id: str,
    req: GraphExtractionRetryRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """Replay only failed source segments recorded by a scoped extraction run."""
    async with session_factory.create_session() as session:
        try:
            result = await graph_extraction_service.retry_failed_segments(
                session,
                workspace_id=context.workspace_id,
                knowledge_base_id=kb_id,
                failed_run_id=run_id,
                actor_id=(context.user.id if context.user else ""),
                reason=req.reason,
            )
        except ValueError as exc:
            await session.rollback()
            message = str(exc)
            status_code = 404 if "not found" in message.lower() else 409
            raise HTTPException(status_code=status_code, detail=message) from exc
        await session.commit()
    return GraphExtractionRunResponse(**result)


@router.get(
    "/{kb_id}/graph/extraction/candidates",
    response_model=GraphExtractionCandidateListResponse,
    dependencies=[Depends(_visible_kb_gate), Depends(require_workspace_capability("knowledge.read"))],
)
async def list_graph_extraction_candidates(
    kb_id: str,
    status: str | None = Query(
        default=None,
        pattern="^(pending|accepted|rejected)$",
    ),
    document_id: str | None = Query(default=None, alias="documentId"),
    limit: int = Query(default=100, ge=1, le=500),
    context: WorkspaceContext = Depends(current_workspace_context),
):
    async with session_factory.create_session() as session:
        kb = await session.scalar(
            select(KnowledgeBase.id).where(
                KnowledgeBase.id == kb_id,
                KnowledgeBase.workspace_id == context.workspace_id,
            )
        )
        if not kb:
            raise HTTPException(status_code=404, detail="Knowledge base not found")
        result = await graph_extraction_service.list_candidates(
            session,
            workspace_id=context.workspace_id,
            knowledge_base_id=kb_id,
            status=status,
            document_id=document_id,
            limit=limit,
        )
    return GraphExtractionCandidateListResponse(**result)


@router.get(
    "/{kb_id}/graph/extraction/candidates/{candidate_id}/disambiguation",
    response_model=GraphCandidateDisambiguationResponse,
    dependencies=[Depends(_visible_kb_gate), Depends(require_workspace_capability("knowledge.read"))],
)
async def suggest_graph_candidate_entities(
    kb_id: str,
    candidate_id: str,
    limit: int = Query(default=5, ge=1, le=20),
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """Return scoped entity suggestions without mutating aliases or facts."""
    async with session_factory.create_session() as session:
        try:
            result = await graph_extraction_service.suggest_candidate_entities(
                session,
                workspace_id=context.workspace_id,
                knowledge_base_id=kb_id,
                candidate_id=candidate_id,
                limit=limit,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    return GraphCandidateDisambiguationResponse(**result)


@router.post(
    "/{kb_id}/graph/extraction/candidates/{candidate_id}/disambiguation/feedback",
    response_model=GraphDisambiguationFeedbackResponse,
    dependencies=[
        Depends(_visible_kb_gate),
        Depends(require_workspace_capability("knowledge.edit")),
        Depends(require_csrf_token),
    ],
)
async def record_graph_candidate_disambiguation_feedback(
    kb_id: str,
    candidate_id: str,
    req: GraphDisambiguationFeedbackRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """Record scoped human feedback without changing aliases or facts."""
    async with session_factory.create_session() as session:
        try:
            result = await graph_extraction_service.record_disambiguation_feedback(
                session,
                workspace_id=context.workspace_id,
                knowledge_base_id=kb_id,
                candidate_id=candidate_id,
                side=req.side,
                suggested_entity_id=req.suggested_entity_id,
                decision=req.decision,
                reason=req.reason,
                actor_id=(context.user.id if context.user else ""),
            )
        except ValueError as exc:
            await session.rollback()
            message = str(exc)
            status_code = 404 if "not found" in message.lower() else 409
            raise HTTPException(status_code=status_code, detail=message) from exc
        await session.commit()
    return GraphDisambiguationFeedbackResponse(**result)

@router.post(
    "/{kb_id}/graph/extraction/candidates/{candidate_id}/review",
    response_model=GraphCandidateReviewResponse,
    dependencies=[
        Depends(_visible_kb_gate),
        Depends(require_workspace_capability("knowledge.edit")),
        Depends(require_csrf_token),
    ],
)
async def review_graph_extraction_candidate(
    kb_id: str,
    candidate_id: str,
    req: GraphCandidateReviewRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """Accept with explicit canonicalization or reject without deleting the candidate."""
    async with session_factory.create_session() as session:
        try:
            result = await graph_extraction_service.review_candidate(
                session,
                workspace_id=context.workspace_id,
                knowledge_base_id=kb_id,
                candidate_id=candidate_id,
                action=req.action,
                actor_id=(context.user.id if context.user else ""),
                reason=req.reason,
                canonical_subject=req.canonical_subject,
                canonical_predicate=req.canonical_predicate,
                canonical_object=req.canonical_object,
                confirm_subject_alias=req.confirm_subject_alias,
                confirm_object_alias=req.confirm_object_alias,
            )
        except ValueError as exc:
            await session.rollback()
            message = str(exc)
            status_code = 404 if "not found" in message.lower() else 409
            raise HTTPException(status_code=status_code, detail=message) from exc
        await session.commit()
    return GraphCandidateReviewResponse(**result)

@router.get(
    "/{kb_id}/graph/versions",
    response_model=GraphDocumentVersionListResponse,
    dependencies=[Depends(_visible_kb_gate), Depends(require_workspace_capability("knowledge.read"))],
)
async def list_graph_document_versions(
    kb_id: str,
    document_id: str | None = Query(default=None, alias="documentId"),
    limit: int = Query(default=100, ge=1, le=500),
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """List auditable document-level graph snapshots."""
    async with session_factory.create_session() as session:
        kb = await session.scalar(
            select(KnowledgeBase).where(
                KnowledgeBase.id == kb_id,
                KnowledgeBase.workspace_id == context.workspace_id,
            )
        )
        if not kb:
            raise HTTPException(status_code=404, detail="Knowledge base not found")
        if document_id:
            document_exists = await session.scalar(
                select(KnowledgeDocument.id).where(
                    KnowledgeDocument.id == document_id,
                    KnowledgeDocument.workspace_id == context.workspace_id,
                    KnowledgeDocument.knowledge_base_id == kb_id,
                )
            )
            if not document_exists:
                raise HTTPException(status_code=404, detail="Document not found")
        result = await graph_service.list_document_versions(
            session,
            workspace_id=context.workspace_id,
            knowledge_base_id=kb_id,
            document_id=document_id,
            limit=limit,
        )
    return GraphDocumentVersionListResponse(**result)


@router.post(
    "/{kb_id}/graph/versions/{version_id}/rollback",
    response_model=GraphRollbackResponse,
    dependencies=[Depends(_visible_kb_gate), Depends(require_workspace_capability("knowledge.edit")), Depends(require_csrf_token)],
)
async def rollback_graph_document_version(
    kb_id: str,
    version_id: str,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """Roll back the active document graph snapshot and persist an audit run."""
    async with session_factory.create_session() as session:
        kb = await session.scalar(
            select(KnowledgeBase).where(
                KnowledgeBase.id == kb_id,
                KnowledgeBase.workspace_id == context.workspace_id,
            )
        )
        if not kb:
            raise HTTPException(status_code=404, detail="Knowledge base not found")
        try:
            result = await graph_service.rollback_document_version(
                session,
                workspace_id=context.workspace_id,
                knowledge_base_id=kb_id,
                version_id=version_id,
            )
        except ValueError as exc:
            await session.rollback()
            status_code = 404 if "not found" in str(exc).lower() else 409
            raise HTTPException(status_code=status_code, detail=str(exc)) from exc
        await session.commit()
    return GraphRollbackResponse(**result)


@router.post(
    "/{kb_id}/graph/search",
    response_model=GraphSearchResponse,
    dependencies=[Depends(_visible_kb_gate), Depends(require_workspace_capability("knowledge.read"))],
)
async def search_graph_rag_p0(
    kb_id: str,
    req: GraphSearchRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """执行带工作区/知识库边界的 Graph RAG P0/P1 混合调试查询。"""
    timed_out = False
    async with session_factory.create_session() as session:
        kb = await session.scalar(
            select(KnowledgeBase).where(
                KnowledgeBase.id == kb_id,
                KnowledgeBase.workspace_id == context.workspace_id,
            )
        )
        if not kb:
            raise HTTPException(status_code=404, detail="知识库不存在")
        try:
            results = await asyncio.wait_for(
                graph_service.search_hybrid(
                    session,
                    workspace_id=context.workspace_id,
                    knowledge_base_id=kb_id,
                    query=req.query,
                    vector_segment_ids=req.vector_segment_ids,
                    top_k=req.top_k,
                    hops=req.hops,
                    as_of=req.as_of,
                    conflict_policy=req.conflict_policy,
                    max_nodes=req.max_nodes,
                ),
                timeout=req.timeout_ms / 1000,
            )
        except TimeoutError:
            timed_out = True
            results = []
            logger.warning("Graph RAG debug search timed out after %d ms for %s", req.timeout_ms, kb_id)
    merged_context = build_hybrid_context(
        req.query,
        graph_results=results,
        max_tokens=req.context_max_tokens,
    )
    return GraphSearchResponse(
        query=req.query,
        results=results,
        total=len(results),
        route=merged_context["route"],
        route_confidence=merged_context["route_confidence"],
        route_reasons=merged_context["route_reasons"],
        context=merged_context["context"],
        timed_out=timed_out,
        context_truncated=merged_context["context_truncated"],
        context_token_estimate=merged_context["context_token_estimate"],
        context_budget_tokens=merged_context["context_budget_tokens"],
        citations=merged_context["citations"],
        as_of=req.as_of,
    )


@router.post("/segmentation/preview", response_model=SegmentationPreviewResponse, dependencies=[Depends(require_workspace_capability("knowledge.edit")), Depends(require_csrf_token)])
async def preview_segmentation(req: SegmentationPreviewRequest):
    """分段效果预览（配置规则后实时预览分段效果，不保存到数据库）。"""
    segments, total = await service.preview_segmentation(req)
    return SegmentationPreviewResponse(segments=segments, total_segments=total)


def _query_log_to_response(item) -> QueryLogResponse:
    hit_results = item.hit_results or []
    return QueryLogResponse(
        id=item.id,
        knowledge_base_id=item.knowledge_base_id,
        content=item.content,
        source=item.source,
        hit_count=len(hit_results),
        retrieval_config=item.retrieval_config or {},
        hit_results=hit_results,
        created_at=format_datetime(item.created_at),
    )


@router.get("/{kb_id}/queries", response_model=QueryLogListResponse, dependencies=[Depends(require_workspace_capability("knowledge.read"))])
async def list_query_logs(
    kb_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """列出知识库的查询日志（含命中结果数）。"""
    actor_id, admin = _kb_actor()
    kb = await service.get_kb(
        kb_id,
        DEFAULT_WORKSPACE_ID(),
        actor_user_id=actor_id,
        actor_is_owner_admin=admin,
    )
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    items, total = await service.list_query_logs(kb_id, DEFAULT_WORKSPACE_ID(), page, page_size)
    return QueryLogListResponse(
        items=[_query_log_to_response(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{kb_id}/queries/statistics", response_model=QueryStatisticsResponse, dependencies=[Depends(require_workspace_capability("knowledge.read"))])
async def get_query_statistics(kb_id: str):
    """获取知识库查询统计面板（总查询次数/平均命中/热门查询/来源分布）。"""
    actor_id, admin = _kb_actor()
    kb = await service.get_kb(
        kb_id,
        DEFAULT_WORKSPACE_ID(),
        actor_user_id=actor_id,
        actor_is_owner_admin=admin,
    )
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    stats = await service.get_query_statistics(kb_id, DEFAULT_WORKSPACE_ID())
    return QueryStatisticsResponse(**stats)


@router.patch("/{kb_id}", response_model=KnowledgeBaseResponse, dependencies=[Depends(_visible_kb_gate), Depends(require_workspace_capability("knowledge.edit")), Depends(require_csrf_token)])
async def update_knowledge_base(
    kb_id: str,
    req: UpdateKnowledgeBaseRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    try:
        logger.info("PATCH /knowledge-bases/%s body=%s", kb_id, req.model_dump(exclude_unset=True))
        result = await service.update_kb(kb_id, DEFAULT_WORKSPACE_ID(), **req.model_dump(exclude_unset=True))
        if not result:
            raise HTTPException(status_code=404, detail="Knowledge base not found")
        # update_kb 已返回纯 dict，直接构造响应
        result.setdefault("document_count", 0)
        await _append_resource_audit(
            context,
            action="knowledge_base.updated",
            resource_type="knowledge_base",
            resource_id=kb_id,
            metadata={"fields": sorted(req.model_dump(exclude_unset=True).keys())},
        )
        return KnowledgeBaseResponse(**result)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("PATCH /knowledge-bases/%s failed: %s", kb_id, str(e))
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{kb_id}", dependencies=[Depends(_visible_kb_gate), Depends(require_workspace_capability("knowledge.delete")), Depends(require_csrf_token)])
async def delete_knowledge_base(
    kb_id: str,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    result = await service.delete_kb(kb_id, DEFAULT_WORKSPACE_ID())
    if not result:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    await _append_resource_audit(
        context,
        action="knowledge_base.deleted",
        resource_type="knowledge_base",
        resource_id=kb_id,
    )
    return {"ok": True}


@router.post("/{kb_id}/documents/upload", response_model=UploadDocumentResponse, dependencies=[Depends(_visible_kb_gate), Depends(require_workspace_capability("knowledge.edit")), Depends(require_csrf_token)])
async def upload_document(
    kb_id: str,
    file: UploadFile = File(...),
    context: WorkspaceContext = Depends(current_workspace_context),
):
    suffix = Path(file.filename or "").suffix.lower()
    supported = {".txt", ".md", ".markdown", ".mdx", ".pdf", ".docx", ".doc", ".xlsx", ".xls", ".htm", ".html", ".csv"}
    if suffix not in supported:
        raise HTTPException(status_code=400, detail=f"Unsupported file format. Supported: {', '.join(supported)}")

    import uuid

    file_id = str(uuid.uuid4())[:8]
    file_name = file.filename or "unknown"
    workspace_id = DEFAULT_WORKSPACE_ID()
    object_name = build_knowledge_upload_object_name(workspace_id, kb_id, file_id, file_name)
    file_bytes = await file.read()

    try:
        object_name = await storage_service.upload_workspace_bytes(
            workspace_id=workspace_id,
            category="knowledge",
            object_id=file_id,
            file_name=file_name,
            data=file_bytes,
            content_type=file.content_type,
            subfolder=kb_id,
        )
        doc = await service.upload_document(
            kb_id,
            workspace_id,
            file_name=file_name,
            file_id=file_id,
            object_name=object_name,
        )
        await _append_resource_audit(
            context,
            action="knowledge_document.uploaded",
            resource_type="knowledge_document",
            resource_id=doc.id,
            metadata={"knowledge_base_id": kb_id, "source_type": "upload"},
        )
        return UploadDocumentResponse(
            id=doc.id,
            name=doc.name,
            path=doc.path or "",
            status=doc.status,
            word_count=doc.word_count,
            token_count=doc.token_count,
            created_at=_format_datetime(doc.created_at),
        )
    except Exception:
        await storage_service.delete_object(object_name)
        raise


@router.post("/{kb_id}/documents/manual", response_model=UploadDocumentResponse, dependencies=[Depends(_visible_kb_gate), Depends(require_workspace_capability("knowledge.edit")), Depends(require_csrf_token)])
async def create_manual_document(
    kb_id: str,
    req: CreateManualDocumentRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    doc = await service.create_manual_document(kb_id, DEFAULT_WORKSPACE_ID(), req.name, req.content)
    await _append_resource_audit(
        context,
        action="knowledge_document.created",
        resource_type="knowledge_document",
        resource_id=doc.id,
        metadata={"knowledge_base_id": kb_id, "source_type": "manual"},
    )
    return UploadDocumentResponse(
        id=doc.id,
        name=doc.name,
        path=doc.path or "",
        status=doc.status,
        word_count=doc.word_count,
        token_count=doc.token_count,
        created_at=_format_datetime(doc.created_at),
    )


@router.get("/{kb_id}/documents", response_model=KnowledgeDocumentListResponse, dependencies=[Depends(_visible_kb_gate), Depends(require_workspace_capability("knowledge.read"))])
async def list_documents(
    kb_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    items, total = await service.list_documents(kb_id, DEFAULT_WORKSPACE_ID(), page, page_size)

    # 批量查询每个文档的 segment hit_count 总和
    doc_ids = [doc.id for doc in items]
    hit_counts: dict[str, int] = {}
    if doc_ids:
        from app.repositories.knowledge_repository import KnowledgeRepository
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            hit_counts = await repo.get_document_hit_counts(doc_ids, DEFAULT_WORKSPACE_ID())

    return KnowledgeDocumentListResponse(
        items=[_doc_to_response(doc, hit_count=hit_counts.get(doc.id, 0)) for doc in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{kb_id}/documents/{doc_id}", dependencies=[Depends(_visible_kb_gate), Depends(require_workspace_capability("knowledge.read"))])
async def get_document(kb_id: str, doc_id: str):
    doc = await service.get_document(doc_id, DEFAULT_WORKSPACE_ID())
    if not doc or doc.knowledge_base_id != kb_id:
        raise HTTPException(status_code=404, detail="Document not found")
    # 计算文件大小（字节）
    content = doc.content or ""
    file_size = len(content.encode("utf-8")) if content else 0
    return {
        "id": doc.id,
        "knowledge_base_id": doc.knowledge_base_id,
        "name": doc.name,
        "path": doc.path or "",
        "source_type": doc.source_type,
        "status": doc.status,
        "word_count": doc.word_count,
        "token_count": doc.token_count,
        "error_message": doc.error_message,
        "graph_extraction_config": doc.graph_extraction_config or {},
        "enabled": doc.enabled,
        "content": content,
        "file_size": file_size,
        "created_at": _format_datetime(doc.created_at),
        "updated_at": _format_datetime(doc.updated_at),
    }


@router.patch(
    "/{kb_id}/documents/{doc_id}/graph-extraction",
    response_model=KnowledgeDocumentResponse,
    dependencies=[
        Depends(_visible_kb_gate),
        Depends(require_workspace_capability("knowledge.edit")),
        Depends(require_csrf_token),
    ],
)
async def update_document_graph_extraction(
    kb_id: str,
    doc_id: str,
    req: UpdateDocumentGraphExtractionRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """Set a document-level override without bypassing the knowledge-base root gate."""
    async with session_factory.create_session() as session:
        document = await session.scalar(
            select(KnowledgeDocument).where(
                KnowledgeDocument.id == doc_id,
                KnowledgeDocument.knowledge_base_id == kb_id,
                KnowledgeDocument.workspace_id == context.workspace_id,
            )
        )
        if document is None:
            raise HTTPException(status_code=404, detail="Document not found")
        document.graph_extraction_config = req.config.model_dump(exclude_none=True)
        await session.commit()
        await session.refresh(document)
    await _append_resource_audit(
        context,
        action="knowledge_document.graph_extraction_updated",
        resource_type="knowledge_document",
        resource_id=doc_id,
        metadata={"knowledge_base_id": kb_id},
    )
    return _doc_to_response(document)

@router.delete("/{kb_id}/documents/{doc_id}", dependencies=[Depends(_visible_kb_gate), Depends(require_workspace_capability("knowledge.delete")), Depends(require_csrf_token)])
async def delete_document(
    kb_id: str,
    doc_id: str,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    result = await service.delete_document(doc_id, DEFAULT_WORKSPACE_ID())
    if not result:
        raise HTTPException(status_code=404, detail="Document not found")
    await _append_resource_audit(
        context,
        action="knowledge_document.deleted",
        resource_type="knowledge_document",
        resource_id=doc_id,
        metadata={"knowledge_base_id": kb_id},
    )
    return {"ok": True}


@router.post("/{kb_id}/documents/{doc_id}/reindex", dependencies=[Depends(require_workspace_capability("knowledge.edit")), Depends(require_csrf_token)])
async def reindex_document(
    kb_id: str,
    doc_id: str,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """重新索引文档（更新向量元数据中的文件名）。

    用于修复旧文档的 source_name 问题，将向量存储中的临时文件名
    更新为实际的文档名称。
    """
    actor_id, admin = _kb_actor()
    kb = await service.get_kb(
        kb_id,
        DEFAULT_WORKSPACE_ID(),
        actor_user_id=actor_id,
        actor_is_owner_admin=admin,
    )
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")

    from app.db.session_factory import session_factory
    from app.repositories.knowledge_repository import KnowledgeRepository

    async with session_factory.create_session() as session:
        repo = KnowledgeRepository(session)
        doc = await repo.get_document(doc_id, DEFAULT_WORKSPACE_ID())
        if not doc or doc.knowledge_base_id != kb_id:
            raise HTTPException(status_code=404, detail="Document not found")

        # 先删除旧的向量数据
        vector_ids = await repo.list_segment_vector_ids(doc_id, DEFAULT_WORKSPACE_ID())
        if vector_ids:
            from app.core.rag.vector_store.pgvector_store import PgVectorStore
            vector_store = PgVectorStore(collection_name=kb_id)
            try:
                await vector_store.delete_by_ids(vector_ids)
            except Exception as exc:
                logger.warning("Failed to delete old vectors: %s", exc)

        # 删除旧的片段记录
        await repo.delete_segments_by_document(doc_id, DEFAULT_WORKSPACE_ID())
        await session.commit()

    # 重新索引
    if doc.source_type == "upload" and doc.path:
        await service._index_document_from_object(kb, doc, object_name=doc.path)
    elif doc.source_type == "manual" and doc.content:
        await service._index_document(kb, doc, content=doc.content)
    else:
        raise HTTPException(status_code=400, detail="Document has no content to reindex")

    await _append_resource_audit(
        context,
        action="knowledge_document.reindexed",
        resource_type="knowledge_document",
        resource_id=doc_id,
        metadata={"knowledge_base_id": kb_id},
    )
    return {"ok": True, "message": "Document reindexed successfully"}


@router.post("/{kb_id}/reindex-all", dependencies=[Depends(require_workspace_capability("knowledge.edit")), Depends(require_csrf_token)])
async def reindex_all_documents(
    kb_id: str,
    req: ReindexAllRequest | None = None,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """重新索引知识库中的所有文档（后台异步执行）。"""
    actor_id, admin = _kb_actor()
    kb = await service.get_kb(
        kb_id,
        DEFAULT_WORKSPACE_ID(),
        actor_user_id=actor_id,
        actor_is_owner_admin=admin,
    )
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")

    # 原子保证：重建使用调用方当前规则，而不是依赖此前某个 PATCH 是否成功到达。
    if req and req.rules is not None:
        await service.update_process_rule(
            kb_id,
            DEFAULT_WORKSPACE_ID(),
            req.mode or "custom",
            req.rules,
        )
        logger.info(
            "Reindex request saved current rule first: kb=%s strategy=%s",
            kb_id,
            req.rules.get("strategy", req.rules.get("chunk_mode", "recursive")),
        )

    docs, total = await service.list_documents(kb_id, DEFAULT_WORKSPACE_ID(), page=1, page_size=1000)

    async def _do_reindex():
        reindexed = 0
        errors = []
        from app.repositories.knowledge_repository import KnowledgeRepository

        # 先把所有文档状态更新为 processing
        async with session_factory.create_session() as session:
            repo = KnowledgeRepository(session)
            for doc in docs:
                await repo.update_document_status(doc.id, DEFAULT_WORKSPACE_ID(), "processing", "")
            await session.commit()
        logger.info("Reindex: updated %d docs to processing", len(docs))

        for doc in docs:
            try:
                async with session_factory.create_session() as session:
                    repo = KnowledgeRepository(session)
                    vector_ids = await repo.list_segment_vector_ids(doc.id, DEFAULT_WORKSPACE_ID())
                    if vector_ids:
                        from app.core.rag.vector_store.pgvector_store import PgVectorStore
                        vector_store = PgVectorStore(collection_name=kb_id)
                        await vector_store.delete_by_ids(vector_ids)
                    await repo.delete_segments_by_document(doc.id, DEFAULT_WORKSPACE_ID())
                    await session.commit()

                if doc.source_type == "upload" and doc.path:
                    await service._index_document_from_object(kb, doc, object_name=doc.path)
                elif doc.source_type == "manual" and doc.content:
                    await service._index_document(kb, doc, content=doc.content)

                # 索引完成后显式更新状态为 completed
                async with session_factory.create_session() as session:
                    repo = KnowledgeRepository(session)
                    await repo.update_document_status(doc.id, DEFAULT_WORKSPACE_ID(), "completed", "")
                    await session.commit()

                reindexed += 1
                logger.info("Reindex: doc %s done (%d/%d)", doc.id, reindexed, len(docs))
            except Exception as exc:
                logger.error("Reindex: doc %s failed: %s", doc.id, str(exc)[:200])
                errors.append({"doc_id": doc.id, "error": str(exc)})
                # 标记为 error 状态
                try:
                    async with session_factory.create_session() as session:
                        repo = KnowledgeRepository(session)
                        await repo.update_document_status(doc.id, DEFAULT_WORKSPACE_ID(), "error", str(exc)[:500])
                        await session.commit()
                except Exception:
                    pass

        result = {"ok": len(errors) == 0, "reindexed": reindexed, "total": total, "errors": errors}
        logger.info("Reindex all done: %s", result)

    # 在后台执行，立即返回（持强引用，防 GC 静默回收）
    spawn_background_task(_do_reindex(), name="kb-reindex")
    await _append_resource_audit(
        context,
        action="knowledge_base.reindex_requested",
        resource_type="knowledge_base",
        resource_id=kb_id,
        metadata={"document_count": total},
    )
    return {"ok": True, "reindexed": 0, "total": total, "message": "重新索引任务已启动，正在后台执行"}


@router.get("/documents/{doc_id}/segments", response_model=DocumentSegmentListResponse, dependencies=[Depends(_visible_doc_gate), Depends(require_workspace_capability("knowledge.read"))])
async def list_segments(
    doc_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    items, total = await service.list_segments(doc_id, DEFAULT_WORKSPACE_ID(), page, page_size)
    return DocumentSegmentListResponse(
        items=[_segment_to_response(seg) for seg in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.put("/segments/{segment_id}", dependencies=[Depends(_visible_segment_gate), Depends(require_workspace_capability("knowledge.edit")), Depends(require_csrf_token)])
async def update_segment(segment_id: str, req: UpdateSegmentRequest):
    result = await service.update_segment(
        segment_id,
        DEFAULT_WORKSPACE_ID(),
        enabled=req.enabled,
        content=req.content,
        keywords=req.keywords,
    )
    if not result:
        raise HTTPException(status_code=404, detail="Segment not found")
    return {"ok": True}


@router.post("/{kb_id}/retrieve", response_model=RetrieveResponse, dependencies=[Depends(_visible_kb_gate), Depends(require_workspace_capability("knowledge.retrieve")), Depends(require_csrf_token)])
async def retrieve(kb_id: str, req: RetrieveRequest):
    return await service.retrieve(kb_id, DEFAULT_WORKSPACE_ID(), req)


@router.get("/{kb_id}/documents/{doc_id}/download", dependencies=[Depends(require_workspace_capability("knowledge.read"))])
async def download_document(kb_id: str, doc_id: str):
    """下载/预览原始文件（对标 Dify 文件预览功能）。

    从 MinIO 读取上传的原始文件，以流式返回供浏览器下载或预览。
    仅对上传类型的文档有效，手动添加的文档无原始文件。
    """
    actor_id, admin = _kb_actor()
    kb = await service.get_kb(
        kb_id,
        DEFAULT_WORKSPACE_ID(),
        actor_user_id=actor_id,
        actor_is_owner_admin=admin,
    )
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")

    from app.db.session_factory import session_factory
    from app.repositories.knowledge_repository import KnowledgeRepository

    async with session_factory.create_session() as session:
        repo = KnowledgeRepository(session)
        doc = await repo.get_document(doc_id, DEFAULT_WORKSPACE_ID())
        if not doc or doc.knowledge_base_id != kb_id:
            raise HTTPException(status_code=404, detail="Document not found")

        if doc.source_type != "upload":
            raise HTTPException(status_code=400, detail="Manual documents cannot be downloaded")

        object_path = service._get_document_object_path(doc)
        if not object_path:
            raise HTTPException(status_code=404, detail="Original file not found")

        try:
            file_data = await asyncio.to_thread(
                storage_service.client.get_object,
                storage_service.bucket,
                object_path,
            )
            content = file_data.read()
            file_data.close()

            suffix = Path(doc.name or "").suffix.lower()
            content_type_map = {
                ".pdf": "application/pdf",
                ".txt": "text/plain; charset=utf-8",
                ".md": "text/plain; charset=utf-8",
                ".markdown": "text/plain; charset=utf-8",
                ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                ".csv": "text/csv; charset=utf-8",
                ".html": "text/html; charset=utf-8",
                ".htm": "text/html; charset=utf-8",
            }
            content_type = content_type_map.get(suffix, "application/octet-stream")

            # 使用 RFC 5987 编码处理中文文件名（HTTP 头部默认 latin-1 不支持中文）
            filename_ascii = doc.name.encode("ascii", errors="ignore").decode("ascii") or "document"
            filename_encoded = quote(doc.name, safe="")

            return Response(
                content=content,
                media_type=content_type,
                headers={
                    "Content-Disposition": f'inline; filename="{filename_ascii}"; filename*=UTF-8\'\'{filename_encoded}',
                    "Cache-Control": "private, max-age=3600",
                },
            )
        except Exception as exc:
            logger.error("Failed to download document %s: %s", doc_id, exc)
            raise HTTPException(status_code=500, detail=f"Failed to download file: {str(exc)}")


# ── Process Rule (Parser Config) ──────────────────────────────────────

@router.get("/{kb_id}/process-rule", response_model=ProcessRuleResponse, dependencies=[Depends(require_workspace_capability("knowledge.read"))])
async def get_process_rule(kb_id: str):
    """获取知识库的处理规则配置（对标 RAGFlow parser_config）。"""
    actor_id, admin = _kb_actor()
    kb = await service.get_kb(
        kb_id,
        DEFAULT_WORKSPACE_ID(),
        actor_user_id=actor_id,
        actor_is_owner_admin=admin,
    )
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")

    rule = await service.get_process_rule(kb_id, DEFAULT_WORKSPACE_ID())
    return ProcessRuleResponse(**rule)


@router.patch("/{kb_id}/process-rule", response_model=ProcessRuleResponse, dependencies=[Depends(require_workspace_capability("knowledge.edit")), Depends(require_csrf_token)])
async def update_process_rule(
    kb_id: str,
    req: UpdateProcessRuleRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """更新知识库的处理规则配置。"""
    actor_id, admin = _kb_actor()
    kb = await service.get_kb(
        kb_id,
        DEFAULT_WORKSPACE_ID(),
        actor_user_id=actor_id,
        actor_is_owner_admin=admin,
    )
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")

    rule = await service.update_process_rule(kb_id, DEFAULT_WORKSPACE_ID(), req.mode, req.rules)
    await _append_resource_audit(
        context,
        action="knowledge_base.process_rule_updated",
        resource_type="knowledge_base",
        resource_id=kb_id,
        metadata={"mode": req.mode},
    )
    return ProcessRuleResponse(**rule)


@router.get("/{kb_id}/documents/{doc_id}/debug", dependencies=[Depends(require_workspace_capability("knowledge.read"))])
async def debug_document(kb_id: str, doc_id: str):
    """调试端点：查看文档的 MinIO 存储信息和向量元数据。"""
    actor_id, admin = _kb_actor()
    kb = await service.get_kb(
        kb_id,
        DEFAULT_WORKSPACE_ID(),
        actor_user_id=actor_id,
        actor_is_owner_admin=admin,
    )
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")

    from sqlalchemy import select

    from app.db.session_factory import session_factory
    from app.models.knowledge import DocumentSegment
    from app.repositories.knowledge_repository import KnowledgeRepository

    async with session_factory.create_session() as session:
        repo = KnowledgeRepository(session)
        doc = await repo.get_document(doc_id, DEFAULT_WORKSPACE_ID())
        if not doc or doc.knowledge_base_id != kb_id:
            raise HTTPException(status_code=404, detail="Document not found")

        object_path = service._get_document_object_path(doc)
        minio_info = None
        if object_path:
            try:
                stat = await asyncio.to_thread(
                    storage_service.client.stat_object,
                    storage_service.bucket,
                    object_path,
                )
                minio_info = {
                    "object_name": object_path,
                    "size": stat.size,
                    "last_modified": stat.last_modified.isoformat() if stat.last_modified else None,
                    "content_type": stat.content_type,
                }
            except Exception as exc:
                minio_info = {"error": str(exc)}

        # 获取片段元数据
        stmt = (
            select(DocumentSegment)
            .where(DocumentSegment.document_id == doc_id)
            .limit(3)
        )
        result = await session.execute(stmt)
        segments = result.scalars().all()

        segment_info = [
            {
                "id": s.id,
                "vector_id": s.vector_id,
                "content_preview": s.content[:100] if s.content else "",
            }
            for s in segments
        ]

    return {
        "document": {
            "id": doc.id,
            "name": doc.name,
            "source_type": doc.source_type,
            "path": doc.path,
            "object_path": object_path,
        },
        "minio": minio_info,
        "segments": segment_info,
    }
