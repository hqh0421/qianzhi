"""Workflow Copilot facade service.

The actual branch-neutral execution path now lives under `agent_chat_service`;
this module remains as a workflow-specific facade to preserve existing API
contracts while the system is migrating toward a generic agent entrypoint.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.abort import AbortSignal
from app.core.agent.copilot_payload import (
    build_workflow_copilot_system_prompt,
    build_workflow_copilot_user_message,
)
from app.core.agent.dynamic_tools.registry_provider import load_agent_tool_registry
from app.core.agent.subagent import (
    WORKFLOW_FINAL_VALIDATION_ERROR_PREFIX,
    _collect_block_id_mapping,
)
from app.core.workflow.guardrails import WorkflowGateError, validate_workflow_for_persistence
from app.libs.logging import get_logger, safe_log_preview
from app.schemas.copilot import WorkflowCopilotEditRequest, WorkflowCopilotEditResponse
from app.services import workflow_service
from app.services.conversation_title_service import auto_title_after_first_turn
from app.services.copilot.response_service import build_assistant_content
from app.services.copilot.runtime_service import run_workflow_copilot_runtime
from app.services.copilot.session_service import resolve_workflow_copilot_session
from app.services.copilot.supervision_service import (
    build_supervised_retry_message,
    collect_workflow_diffs,
    merge_workflow_diffs,
    supervise_workflow_copilot_edit,
)
from app.services.workflow_preview_service import create_workflow_preview

logger = get_logger("service.copilot")


def _extract_workflow_preview(tool_calls) -> dict[str, Any] | None:
    """Return the newest preview, including previews nested in sub-agent calls."""
    for call in reversed(tool_calls or []):
        if isinstance(call, dict):
            result = call.get("result") or {}
        else:
            result = call.result or {}
        data = result.get("data") if isinstance(result, dict) else None
        nested = data.get("toolCalls") if isinstance(data, dict) else None
        if isinstance(nested, list):
            preview = _extract_workflow_preview(nested)
            if preview:
                return preview
        if isinstance(data, dict) and isinstance(data.get("workflowPreview"), dict):
            return data["workflowPreview"]
    return None


async def edit_workflow_with_copilot(
    session: AsyncSession,
    workflow_id: str,
    request: WorkflowCopilotEditRequest,
    *,
    model_config=None,
    progress_callback=None,
    abort_signal: AbortSignal | None = None,
    trusted_actor_id: str | None = None,
) -> WorkflowCopilotEditResponse:
    if not request.workspace_id:
        raise ValueError("缺少工作区上下文")
    workflow = await workflow_service.get_workflow_db(
        session, workflow_id, tenant_id=request.workspace_id
    )
    if not workflow:
        raise ValueError(f"工作流 {workflow_id} 不存在")

    session_context = await resolve_workflow_copilot_session(
        session,
        workflow_id=workflow_id,
        workspace_id=request.workspace_id,
        conversation_id=request.conversation_id,
        user_prompt=request.prompt,
        model_config=model_config,
    )

    registry = await load_agent_tool_registry(session=session, workspace_id=request.workspace_id)
    system_prompt, prompt_meta = build_workflow_copilot_system_prompt(registry)
    user_message, context_meta = build_workflow_copilot_user_message(workflow, request.prompt)
    base_workflow = workflow
    logger.info(
        "Workflow copilot dynamic prompt ready: tools=%d nodeTypes=%d promptLen=%d toolNames=%s",
        prompt_meta["toolCount"],
        prompt_meta["nodeTypeCount"],
        prompt_meta["promptLen"],
        prompt_meta["toolNames"],
    )
    logger.info(
        "Workflow copilot user context ready: workflow=%s nodes=%d edges=%d messageLen=%d snapshot=%s",
        context_meta["workflowId"],
        context_meta["nodeCount"],
        context_meta["edgeCount"],
        context_meta["messageLen"],
        safe_log_preview(context_meta.get("workflowSnapshot"), limit=1200),
    )
    logger.info(
        "Workflow copilot request start: workflow=%s conversation=%s apply=%s dryRun=%s maxSteps=%d promptMeta=%s contextMeta=%s userPrompt=%s",
        workflow_id,
        session_context.conversation.id,
        request.apply,
        request.dry_run,
        request.max_steps,
        safe_log_preview(prompt_meta, limit=1200),
        safe_log_preview(context_meta, limit=1200),
        safe_log_preview(request.prompt, limit=500),
    )

    # 编辑前创建检查点，便于回滚（仅在非 dryRun 模式）
    if not request.dry_run:
        from app.services.workflow_checkpoint_service import WorkflowCheckpointService
        checkpoint_service = WorkflowCheckpointService(session)
        checkpoint = await checkpoint_service.create_checkpoint(
            workflow_id=workflow_id,
            conversation_id=session_context.conversation.id,
            label=f"Before edit: {request.prompt[:30]}",
            tenant_id=request.workspace_id,
        )
        if checkpoint:
            logger.info("Pre-edit checkpoint created: %s", checkpoint["id"])

    runtime_response = await run_workflow_copilot_runtime(
        workflow_id=workflow_id,
        workspace_id=request.workspace_id,
        system_prompt=system_prompt,
        history_messages=session_context.history_messages,
        user_message=user_message,
        max_steps=request.max_steps,
        model_config=model_config,
        session=session,
        progress_callback=progress_callback,
        abort_signal=abort_signal,
        dry_run=request.dry_run,
        initial_workflow_preview=base_workflow if request.dry_run else None,
        trusted_actor_id=trusted_actor_id,
    )
    workflow_diff = merge_workflow_diffs(collect_workflow_diffs(runtime_response.tool_calls))
    supervision = supervise_workflow_copilot_edit(request.prompt, runtime_response.tool_calls, workflow_diff)

    retry_supervision = None
    if supervision["errors"] and supervision.get("shouldRetry"):
        retry_preview = _extract_workflow_preview(runtime_response.tool_calls) if request.dry_run else None
        retry_mapping: dict[str, str] = {}
        for call in runtime_response.tool_calls or []:
            result = call.result if hasattr(call, "result") else call.get("result", {})
            data = result.get("data") if isinstance(result, dict) else None
            nested = data.get("toolCalls") if isinstance(data, dict) else None
            if isinstance(nested, list):
                retry_mapping.update(_collect_block_id_mapping(nested))
        retry_message = build_supervised_retry_message(user_message, supervision["errors"])
        logger.warning(
            "Workflow copilot supervision retry: workflow=%s conversation=%s errors=%s",
            workflow_id,
            session_context.conversation.id,
            supervision["errors"],
        )
        runtime_response = await run_workflow_copilot_runtime(
            workflow_id=workflow_id,
            workspace_id=request.workspace_id,
            system_prompt=system_prompt,
            history_messages=session_context.history_messages,
            user_message=retry_message,
            max_steps=max(request.max_steps, 6),
            model_config=model_config,
            session=session,
            progress_callback=progress_callback,
            abort_signal=abort_signal,
            dry_run=request.dry_run,
            initial_workflow_preview=retry_preview or (base_workflow if request.dry_run else None),
            initial_block_id_mapping=retry_mapping,
        )
        workflow_diff = merge_workflow_diffs(collect_workflow_diffs(runtime_response.tool_calls))
        retry_supervision = supervise_workflow_copilot_edit(request.prompt, runtime_response.tool_calls, workflow_diff)
        supervision = retry_supervision

    runtime_errors = list(runtime_response.errors or [])
    runtime_errors.extend(supervision["errors"])
    updated_workflow = _extract_workflow_preview(runtime_response.tool_calls) if request.dry_run else None
    if updated_workflow is None:
        updated_workflow = await workflow_service.get_workflow_db(
            session, workflow_id, tenant_id=request.workspace_id
        )
    if updated_workflow:
        try:
            validate_workflow_for_persistence(updated_workflow)
        except WorkflowGateError as exc:
            runtime_errors = [
                error
                for error in runtime_errors
                if not str(error).startswith(WORKFLOW_FINAL_VALIDATION_ERROR_PREFIX)
            ]
            final_validation_error = str(exc)
            if final_validation_error not in runtime_errors:
                runtime_errors.append(final_validation_error)
            logger.warning(
                "Workflow copilot final gate failed: workflow=%s conversation=%s error=%s report=%s",
                workflow_id,
                session_context.conversation.id,
                final_validation_error[:500],
                safe_log_preview(exc.report, limit=1600),
            )
        else:
            # A failed sub-agent validation is an observation that should cause
            # another edit attempt. Once the final deterministic gate passes,
            # those historical structure errors have been successfully repaired.
            runtime_errors = [
                error
                for error in runtime_errors
                if not str(error).startswith(WORKFLOW_FINAL_VALIDATION_ERROR_PREFIX)
            ]

    logger.info(
        "Workflow copilot request finished: workflow=%s conversation=%s status=%s toolCalls=%d errors=%d workflowDiff=%s response=%s",
        workflow_id,
        session_context.conversation.id,
        "failed" if runtime_errors else runtime_response.status,
        len(runtime_response.tool_calls or []),
        len(runtime_errors),
        safe_log_preview(workflow_diff, limit=1200),
        safe_log_preview(runtime_response.model_dump(by_alias=True), limit=1800),
    )

    status = "failed" if runtime_errors else runtime_response.status
    content = build_assistant_content(runtime_response.content, runtime_response.tool_calls, runtime_errors)
    workflow_preview = None
    if request.dry_run and status != "failed" and updated_workflow:
        workflow_preview = await create_workflow_preview(
            workflow_id=workflow_id,
            workspace_id=request.workspace_id,
            conversation_id=session_context.conversation.id,
            workflow=updated_workflow,
            workflow_diff=workflow_diff,
            tool_calls=[call.model_dump(by_alias=True) for call in runtime_response.tool_calls],
            base_workflow=base_workflow,
        )
    await session_context.repository.add_message(
        session_context.conversation,
        role="assistant",
        content=content,
        tool_calls=[call.model_dump(by_alias=True) for call in runtime_response.tool_calls],
        workflow_diff=workflow_diff,
        metadata={
            "source": "workflow_copilot_edit",
            "status": status,
            "tokens": runtime_response.tokens,
            "toolCallCount": len(runtime_response.tool_calls or []),
            "supervision": supervision,
            "retrySupervision": retry_supervision,
            "promptMeta": prompt_meta,
            "contextMeta": context_meta,
            "workflowPreview": workflow_preview,
            # The preview cache is only an acceleration layer. Keep the actual
            # snapshot with the conversation so a reload or process restart
            # does not make an already-rendered preview impossible to confirm.
            "workflowPreviewSnapshot": {
                **(workflow_preview or {}),
                "workflow": updated_workflow,
                "workflowDiff": workflow_diff,
                "toolCalls": [call.model_dump(by_alias=True) for call in runtime_response.tool_calls],
            } if workflow_preview else None,
        },
    )
    await auto_title_after_first_turn(
        session,
        session_context.conversation,
        session_context.repository,
        user_prompt=request.prompt,
        assistant_response=content,
        model_config=model_config,
    )

    return WorkflowCopilotEditResponse(
        workflowId=workflow_id,
        conversationId=session_context.conversation.id,
        content=content,
        status=status,
        toolCalls=runtime_response.tool_calls,
        workflowDiff=workflow_diff,
        workflow=updated_workflow,
        workflowPreviewId=workflow_preview.get("id") if workflow_preview else None,
        workflowPreview=workflow_preview,
        errors=runtime_errors,
    )
