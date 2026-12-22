"""Workspace-agent handler for the generic agent chat dispatcher."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.agent_chat import AgentChatRequest, AgentChatResponse
from app.services import workflow_service
from app.services.agent_attachment_service import parse_agent_attachments
from app.services.agent_branch_resolver import AgentBranch
from app.services.agent_chat_handlers.common import (
    build_history_messages,
    emit_progress,
    log_agent_turn_end,
    log_agent_turn_start,
    summarize_attachments,
    summarize_resource_refs,
)
from app.services.agent_event_store import PinnedRunCorrelation
from app.services.agent_session_service import resolve_agent_session
from app.services.conversation_title_service import auto_title_after_first_turn
from app.services.workspace_agent.payload import (
    build_workspace_agent_mock_response,
    build_workspace_agent_system_prompt,
    build_workspace_agent_user_message,
)
from app.services.workspace_agent.runtime_service import run_workspace_agent_runtime
from app.services.workspace_agent.workflow_intent import resolve_workspace_workflow_intent

WORKSPACE_HISTORY_LIMIT = 20


async def _load_table_context(
    session: AsyncSession,
    workspace_id: str,
    resource_summary: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    table_refs = [item for item in resource_summary if item.get("type") == "table" and item.get("id")]
    if not table_refs:
        return []
    from app.services.data_table_service import DataTableService, row_to_response

    service = DataTableService(session)
    summaries: list[dict[str, Any]] = []
    for ref in table_refs[:5]:
        try:
            table = await service.get_table(str(ref["id"]), workspace_id)
            if not table:
                continue
            rows, total = await service.query_rows(table.id, workspace_id, limit=5, include_total=True)
            summaries.append(
                {
                    "type": "table_context",
                    "id": table.id,
                    "title": table.name,
                    "rowCount": total,
                    "columns": (table.schema or {}).get("columns", []),
                    "previewRows": [row_to_response(row).model_dump(by_alias=True) for row in rows],
                }
            )
        except Exception as exc:
            summaries.append({"type": "table_context", "id": ref.get("id"), "error": str(exc)})
    return summaries


async def handle_workspace_agent_chat(
    session: AsyncSession,
    branch: AgentBranch,
    request: AgentChatRequest,
    model_config: Any | None = None,
    progress_callback=None,
    *,
    abort_signal=None,
    trusted_actor_id: str | None = None,
    pinned_run: PinnedRunCorrelation | None = None,
) -> AgentChatResponse:
    """Execute a workspace-scoped generic assistant turn."""

    session_context = await resolve_agent_session(
        session,
        surface=branch.surface,
        workflow_id=branch.workflow_id,
        workspace_id=branch.workspace_id,
        conversation_id=request.conversation_id,
        title="工作区智能体",
        create_new_on_missing_id=True,
    )
    started_at = log_agent_turn_start(branch, request, session_context.conversation.id)
    is_approval_resume = bool(request.approval_id)
    is_approval_rejection = is_approval_resume and request.approval_decision == "reject"
    attachment_summary = [] if is_approval_resume else summarize_attachments(request.attachments)
    resource_summary = [] if is_approval_resume else summarize_resource_refs(request.resource_refs)
    table_context = await _load_table_context(session, branch.workspace_id, resource_summary)
    if table_context:
        resource_summary = [*resource_summary, *table_context]

    workflow_intent = resolve_workspace_workflow_intent(
        request.prompt,
        resource_summary,
        branch.workflow_id,
    )
    workflow_id = workflow_intent.workflow_id
    if is_approval_resume and not workflow_id:
        from app.services.agent_runtime_state_service import get_runtime_state

        saved_state = await get_runtime_state(
            session,
            request.approval_id or "",
            workspace_id=branch.workspace_id,
        )
        if saved_state:
            workflow_id = saved_state.workflow_id
    if workflow_intent.action == "create" and not is_approval_resume:
        saved_workflow = await workflow_service.save_workflow_db(
            session,
            workflow_service.create_blank_workflow(request.prompt),
            tenant_id=branch.workspace_id,
        )
        workflow_id = saved_workflow["id"]
        await emit_progress(
            progress_callback,
            {
                "type": "tool_completed",
                "tool": "create_workflow",
                "ok": True,
                "summary": f"已创建新的工作流：{saved_workflow.get('name') or workflow_id}",
            },
        )

    parsed_attachments: list[dict[str, Any]] = []
    if request.attachments and not is_approval_resume:
        await emit_progress(progress_callback, {"type": "tool_started", "tool": "parse_files"})
        parsed_attachments = await parse_agent_attachments(
            request.attachments,
            session=session,
            workspace_id=branch.workspace_id,
        )
        parsed_ok = sum(1 for item in parsed_attachments if item.get("content"))
        parsed_errors = [str(item.get("error")) for item in parsed_attachments if item.get("error")]
        await emit_progress(
            progress_callback,
            {
                "type": "tool_completed",
                "tool": "parse_files",
                "ok": parsed_ok > 0,
                "summary": f"已读取 {parsed_ok}/{len(parsed_attachments)} 个附件",
                "errors": parsed_errors,
            },
        )

    if is_approval_resume:
        if is_approval_rejection:
            await session_context.repository.add_message(
                session_context.conversation,
                role="user",
                content=request.prompt,
                metadata={
                    "source": "workspace_agent_approval",
                    "approvalId": request.approval_id,
                    "approvalDecision": "rejected",
                    "approvalFeedback": request.approval_feedback,
                },
            )
        history_messages = []
        system_prompt = ""
        user_message = ""
        prompt_meta = {"approvalResume": True}
        enabled_skills = []
        if hasattr(session, "execute"):
            from app.repositories.workspace_skill_repository import WorkspaceSkillRepository

            enabled_skills = await WorkspaceSkillRepository(session).list(
                branch.workspace_id,
                enabled_only=True,
            )
        system_prompt, native_prompt_meta = build_workspace_agent_system_prompt(
            branch.workspace_id,
            enabled_skills,
        )
        prompt_meta = {**native_prompt_meta, "approvalResume": True}
        context_meta = {"approvalId": request.approval_id}
    else:
        await session_context.repository.add_message(
            session_context.conversation,
            role="user",
            content=request.prompt,
            metadata={
                "source": "workspace_agent_chat",
                "attachments": attachment_summary,
                "resourceRefs": resource_summary,
                "parsedFiles": [
                    {
                        "id": item.get("id"),
                        "name": item.get("name"),
                        "chars": item.get("chars"),
                        "error": item.get("error"),
                        "truncated": item.get("truncated", False),
                    }
                    for item in parsed_attachments
                ],
            },
        )
        history_rows = await session_context.repository.list_messages(
            session_context.conversation.id,
            session_context.conversation.workspace_id,
            limit=WORKSPACE_HISTORY_LIMIT + 1,
        )
        # 使用上下文压缩服务
        from app.services.context_compression_service import compress_if_needed
        history_messages = await compress_if_needed(
            session,
            session_context.conversation,
            history_rows[:-1],
            model_config,
        )
        history_messages = build_history_messages(history_messages)
        enabled_skills = []
        if hasattr(session, "execute"):
            from app.repositories.workspace_skill_repository import WorkspaceSkillRepository

            enabled_skills = await WorkspaceSkillRepository(session).list(
                branch.workspace_id,
                enabled_only=True,
            )
        system_prompt, prompt_meta = build_workspace_agent_system_prompt(
            branch.workspace_id,
            enabled_skills,
        )
        user_message, context_meta = build_workspace_agent_user_message(
            request.prompt,
            attachment_summary,
            resource_summary,
            parsed_attachments,
        )
    runtime_response = await run_workspace_agent_runtime(
        workspace_id=branch.workspace_id,
        conversation_id=session_context.conversation.id,
        system_prompt=system_prompt,
        history_messages=history_messages,
        user_message=user_message,
        max_steps=request.max_steps,
        model_config=model_config,
        session=session,
        progress_callback=progress_callback,
        abort_signal=abort_signal,
        approval_mode=request.approval_mode,
        approved_tool_call_keys=request.approved_tool_call_keys,
        approval_id=request.approval_id,
        approval_decision=request.approval_decision,
        approval_feedback=request.approval_feedback,
        routing_prompt=request.prompt,
        has_attachments=bool(request.attachments),
        has_resource_refs=bool(request.resource_refs),
        trusted_actor_id=trusted_actor_id,
        pinned_run=pinned_run,
    )
    route_decision = dict(runtime_response.structured.get("routeDecision") or {})
    if route_decision:
        context_meta = {**context_meta, "routeDecision": route_decision}
    intent_decision = runtime_response.structured.get("intentDecision")
    if intent_decision is not None:
        context_meta = {**context_meta, "intentDecision": intent_decision}
    response_text = runtime_response.content or build_workspace_agent_mock_response(
        request.prompt,
        branch.workspace_id,
        resource_summary,
    )
    token_count = int((runtime_response.tokens or {}).get("total", 0))
    model_name = runtime_response.model
    citations = [citation.model_dump(by_alias=True) for citation in (runtime_response.citations or [])]
    approval_requests = list(runtime_response.structured.get("approvalRequests") or [])
    from app.services.workspace_agent.payload import extract_skill_execution_metadata

    skill_meta = extract_skill_execution_metadata(runtime_response.tool_calls or [])
    runtime_response.structured = {**runtime_response.structured, **skill_meta}
    if is_approval_resume:
        prior_messages = await session_context.repository.list_messages(
            session_context.conversation.id,
            session_context.conversation.workspace_id,
            limit=WORKSPACE_HISTORY_LIMIT,
        )
        for prior in reversed(prior_messages):
            prior_metadata = dict(prior.metadata_ or {})
            prior_approvals = prior_metadata.get("approvalRequests")
            if not isinstance(prior_approvals, list):
                continue
            if any(item.get("approvalId") == request.approval_id for item in prior_approvals if isinstance(item, dict)):
                prior.metadata_ = {
                    **prior_metadata,
                    "approvalRequests": [],
                    "approvalStatus": "rejected" if is_approval_rejection else "approved",
                    "approvalFeedback": request.approval_feedback if is_approval_rejection else None,
                }
                session.add(prior)
                break
    trace = log_agent_turn_end(
        branch,
        session_context.conversation.id,
        runtime_response.status,
        response_text,
        started_at=started_at,
        token_count=token_count,
        extra={
            "model": model_name,
            "attachmentCount": len(attachment_summary),
            "resourceCount": len(resource_summary),
            "parsedAttachmentCount": len(parsed_attachments),
            "parsedAttachmentChars": sum(int(item.get("chars") or 0) for item in parsed_attachments),
            "toolCallCount": len(runtime_response.tool_calls or []),
            "promptMeta": prompt_meta,
            "contextMeta": context_meta,
            "approvalRequests": approval_requests,
            "citations": citations,
            **skill_meta,
        },
    )

    assistant_message = await session_context.repository.add_message(
        session_context.conversation,
        role="assistant",
        content=response_text,
        tool_calls=[call.model_dump(by_alias=True) for call in runtime_response.tool_calls],
        metadata={
            "source": "workspace_agent_chat",
            "model": model_name,
            "tokens": runtime_response.tokens,
            "trace": trace,
            "attachments": attachment_summary,
            "resourceRefs": resource_summary,
            "parsedFiles": [
                {
                    "id": item.get("id"),
                    "name": item.get("name"),
                    "chars": item.get("chars"),
                    "error": item.get("error"),
                    "truncated": item.get("truncated", False),
                }
                for item in parsed_attachments
            ],
            "promptMeta": prompt_meta,
            "contextMeta": context_meta,
            "approvalRequests": approval_requests,
            "citations": citations,
            **skill_meta,
        },
    )
    if not is_approval_resume:
        await auto_title_after_first_turn(
            session,
            session_context.conversation,
            session_context.repository,
            user_prompt=request.prompt,
            assistant_response=response_text,
            model_config=model_config,
        )

    workflow = None
    if workflow_id and runtime_response.status == "succeeded":
        workflow = await workflow_service.get_workflow_db(
            session,
            workflow_id,
            tenant_id=branch.workspace_id,
        )

    response = AgentChatResponse(
        surface=branch.surface,
        workflowId=workflow_id,
        workspaceId=branch.workspace_id,
        conversationId=session_context.conversation.id,
        content=response_text,
        status=runtime_response.status,
        toolCalls=runtime_response.tool_calls,
        citations=runtime_response.citations,
        workflowDiff={},
        workflow=workflow,
        approvalRequests=approval_requests,
        selectedSkill=skill_meta["selectedSkill"],
        loadedSkills=skill_meta["loadedSkills"],
        skillExecutions=skill_meta["skillExecutions"],
        intentDecision=intent_decision,
        errors=runtime_response.errors,
    )
    if runtime_response.status == "succeeded" and (runtime_response.content or "").strip():
        response._terminal_message_id = assistant_message.id
    return response
