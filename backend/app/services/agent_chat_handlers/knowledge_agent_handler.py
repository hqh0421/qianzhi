"""Knowledge-agent handler for the generic agent chat dispatcher."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.db_transaction import release_transaction_before_external_wait
from app.schemas.agent_chat import AgentChatRequest, AgentChatResponse
from app.schemas.agent_runtime import AgentCitation
from app.schemas.knowledge import RetrieveRequest
from app.services.agent_branch_resolver import AgentBranch
from app.services.agent_chat_handlers.common import (
    complete_text_turn,
    emit_progress,
    log_agent_turn_end,
    log_agent_turn_start,
    summarize_attachments,
    summarize_resource_refs,
)
from app.services.agent_session_service import resolve_agent_session
from app.services.conversation_title_service import auto_title_after_first_turn
from app.services.knowledge_service import KnowledgeService

KNOWLEDGE_HISTORY_LIMIT = 16


async def handle_knowledge_agent_chat(
    session: AsyncSession,
    branch: AgentBranch,
    request: AgentChatRequest,
    model_config: Any | None = None,
    progress_callback=None,
    *,
    abort_signal=None,
    trusted_actor_id: str | None = None,
) -> AgentChatResponse:
    """Execute a knowledge-scoped generic assistant turn."""

    del abort_signal, trusted_actor_id
    if not branch.workspace_id:
        raise ValueError("knowledge_agent 需要 workspaceId")

    session_context = await resolve_agent_session(
        session,
        surface=branch.surface,
        workflow_id=branch.workflow_id,
        workspace_id=branch.workspace_id,
        conversation_id=request.conversation_id,
        title="知识库助手",
        create_new_on_missing_id=True,
    )
    started_at = log_agent_turn_start(branch, request, session_context.conversation.id)
    attachment_summary = summarize_attachments(request.attachments)
    resource_summary = summarize_resource_refs(request.resource_refs)

    await session_context.repository.add_message(
        session_context.conversation,
        role="user",
        content=request.prompt,
        metadata={
            "source": "knowledge_agent_chat",
            "attachments": attachment_summary,
            "resourceRefs": resource_summary,
        },
    )

    await emit_progress(progress_callback, {"type": "model_step_started", "step": 1})
    await emit_progress(
        progress_callback,
        {
            "type": "model_step_completed",
            "step": 1,
            "toolCalls": ["retrieve_knowledge"],
        },
    )
    await emit_progress(progress_callback, {"type": "tool_started", "tool": "retrieve_knowledge"})
    knowledge_context = await _resolve_knowledge_context(branch.workspace_id, request)
    hit_count = sum(len(item.get("hits", [])) for item in knowledge_context)
    await emit_progress(
        progress_callback,
        {
            "type": "tool_completed",
            "tool": "retrieve_knowledge",
            "ok": True,
            "summary": f"知识检索完成，命中 {hit_count} 条内容",
        },
    )
    history_rows = await session_context.repository.list_messages(
        session_context.conversation.id,
        session_context.conversation.workspace_id,
        limit=KNOWLEDGE_HISTORY_LIMIT + 1,
    )
    # 使用上下文压缩服务
    from app.services.context_compression_service import compress_if_needed

    history_messages = await compress_if_needed(
        session,
        session_context.conversation,
        history_rows[:-1],
        model_config,
    )
    messages = _build_knowledge_messages(history_messages, request.prompt, knowledge_context)

    await emit_progress(progress_callback, {"type": "model_step_started", "step": 2})
    await release_transaction_before_external_wait(session)
    response_text, token_count, model_name = await complete_text_turn(
        messages=messages,
        model_config=model_config,
        mock_text=_build_mock_knowledge_response(request.prompt, knowledge_context),
    )
    await emit_progress(
        progress_callback,
        {
            "type": "model_step_completed",
            "step": 2,
            "contentPreview": response_text[:240],
        },
    )
    citations = _build_knowledge_citations(knowledge_context)
    trace = log_agent_turn_end(
        branch,
        session_context.conversation.id,
        "succeeded",
        response_text,
        started_at=started_at,
        token_count=token_count,
        extra={
            "model": model_name,
            "knowledgeBaseIds": [item["knowledgeBaseId"] for item in knowledge_context],
            "hitCount": sum(len(item["hits"]) for item in knowledge_context),
            "graphResultCount": sum(len(item.get("graphResults", [])) for item in knowledge_context),
            "retrievalRoutes": [item.get("retrievalRoute", "vector_first") for item in knowledge_context],
        },
    )

    await session_context.repository.add_message(
        session_context.conversation,
        role="assistant",
        content=response_text,
        metadata={
            "source": "knowledge_agent_chat",
            "model": model_name,
            "tokens": token_count,
            "trace": trace,
            "attachments": attachment_summary,
            "resourceRefs": resource_summary,
            "knowledgeContext": knowledge_context,
            "citations": [citation.model_dump(by_alias=True) for citation in citations],
        },
    )
    await auto_title_after_first_turn(
        session,
        session_context.conversation,
        session_context.repository,
        user_prompt=request.prompt,
        assistant_response=response_text,
        model_config=model_config,
    )

    return AgentChatResponse(
        surface=branch.surface,
        workflowId=branch.workflow_id,
        workspaceId=branch.workspace_id,
        conversationId=session_context.conversation.id,
        content=response_text,
        status="succeeded",
        toolCalls=[],
        citations=citations,
        workflowDiff={},
        workflow=None,
        errors=[],
    )


def _build_knowledge_citations(knowledge_context: list[dict[str, Any]]) -> list[AgentCitation]:
    citations: list[AgentCitation] = []
    seen: set[tuple[str, str]] = set()
    for item in knowledge_context:
        kb_id = str(item.get("knowledgeBaseId") or "")
        for citation in item.get("citations", [])[:12]:
            segment_id = str(citation.get("segment_id") or citation.get("source_segment_id") or "")
            document_id = str(citation.get("document_id") or "")
            key = (kb_id, document_id or segment_id or str(citation.get("id") or ""))
            if key in seen:
                continue
            seen.add(key)
            document_name = str(citation.get("document_name") or citation.get("source_type") or "知识图谱事实")
            citations.append(
                AgentCitation(
                    type="knowledge",
                    title=document_name,
                    url=f"knowledge://{kb_id}/{document_id or segment_id}" if kb_id else None,
                    documentId=document_id,
                    documentName=document_name,
                    snippet=f"{citation.get('source_type', 'graph_fact')} / {segment_id}"[:260],
                    score=citation.get("score"),
                    toolName="knowledge_agent",
                    sourceIndex=len(citations) + 1,
                )
            )
        for hit in item.get("hits", [])[:8]:
            document_id = str(hit.get("documentId") or "")
            document_name = str(hit.get("documentName") or "知识库文档")
            key = (kb_id, document_id or document_name)
            if key in seen:
                continue
            seen.add(key)
            citations.append(
                AgentCitation(
                    type="knowledge",
                    title=document_name,
                    url=f"knowledge://{kb_id}/{document_id}" if kb_id or document_id else None,
                    documentId=document_id,
                    documentName=document_name,
                    snippet=str(hit.get("content") or "")[:260],
                    score=hit.get("score"),
                    toolName="knowledge_agent",
                    sourceIndex=len(citations) + 1,
                )
            )
    return citations


async def _resolve_knowledge_context(workspace_id: str, request: AgentChatRequest) -> list[dict[str, Any]]:
    service = KnowledgeService()
    target_ids = []
    for ref in request.resource_refs:
        payload = ref.model_dump(by_alias=True) if hasattr(ref, "model_dump") else ref
        if str(payload.get("type") or "") == "knowledgebase" and payload.get("id"):
            target_ids.append(str(payload["id"]))
    if not target_ids:
        items, _ = await service.list_kbs(workspace_id, page=1, page_size=3)
        target_ids = [item.id for item in items[:3]]

    contexts: list[dict[str, Any]] = []
    for kb_id in target_ids[:3]:
        try:
            result = await service.retrieve(
                kb_id,
                workspace_id,
                RetrieveRequest(query=request.prompt, top_k=3, search_method="hybrid_search"),
            )
            contexts.append(
                {
                    "knowledgeBaseId": kb_id,
                    "retrievalRoute": result.retrieval_route,
                    "routeConfidence": result.route_confidence,
                    "routeReasons": result.route_reasons,
                    "graphResults": result.graph_results,
                    "context": result.context,
                    "citations": result.citations,
                    "hits": [
                        {
                            "documentId": item.document_id,
                            "documentName": item.document_name,
                            "score": item.score,
                            "content": item.content[:1200],
                        }
                        for item in result.results
                    ],
                }
            )
        except Exception as exc:
            contexts.append(
                {
                    "knowledgeBaseId": kb_id,
                    "hits": [],
                    "error": str(exc)[:300],
                }
            )
    return contexts


def _build_knowledge_messages(
    history_messages, prompt: str, knowledge_context: list[dict[str, Any]]
) -> list[dict[str, str]]:
    system = (
        "你是千智知识库助手。\n"
        "你的职责是基于知识库检索结果回答问题、做摘要和引用整理。\n"
        "优先依据检索命中内容作答，不要脱离资料臆测。\n"
        "如果检索结果不足，要明确说明。\n"
        "输出必须使用中文。"
    )
    context_blocks = []
    for item in knowledge_context:
        hit_blocks = []
        for hit in item.get("hits", []):
            hit_blocks.append(
                f"文档: {hit.get('documentName') or hit.get('documentId')}\n"
                f"分数: {hit.get('score')}\n"
                f"内容: {hit.get('content')}"
            )
        merged_context = item.get("context") or "\n\n".join(hit_blocks)
        route_note = f"\n检索路由: {item.get('retrievalRoute', 'vector_first')}"
        context_blocks.append(
            f"知识库: {item.get('knowledgeBaseId')}{route_note}\n"
            + (merged_context if merged_context else f"错误: {item.get('error') or '无命中'}")
        )
    user_content = prompt.strip() + "\n\n" + "\n\n".join(context_blocks)
    messages: list[dict[str, str]] = [{"role": "system", "content": system}]
    messages.extend({"role": item.role, "content": item.content} for item in history_messages)
    messages.append({"role": "user", "content": user_content})
    return messages


def _build_mock_knowledge_response(prompt: str, knowledge_context: list[dict[str, Any]]) -> str:
    kb_ids = "、".join(item.get("knowledgeBaseId", "") for item in knowledge_context) or "无知识库"
    hit_count = sum(len(item.get("hits", [])) for item in knowledge_context)
    return (
        "## 知识库助手\n\n"
        f"知识库: {kb_ids}\n"
        f"命中数: {hit_count}\n\n"
        f"你的问题: {prompt[:300]}\n\n"
        "当前已接入真实知识库检索链路，后续继续补引用高亮、结果过滤和 trace 细化。"
    )
