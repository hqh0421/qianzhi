"""Workflow Copilot service.

This service coordinates workflow-scoped Copilot editing. It keeps the API
layer thin, persists the conversation trail, and delegates executable changes
to AgentRuntime workflow tools.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.copilot_payload import (
    build_workflow_copilot_system_prompt,
    build_workflow_copilot_user_message,
)
from app.core.agent.runtime import AgentRuntime
from app.core.agent.tools import create_default_agent_tool_registry
from app.libs.logging import get_logger, safe_log_preview
from app.repositories.conversation_repository import ConversationRepository
from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunRequest
from app.schemas.copilot import WorkflowCopilotEditRequest, WorkflowCopilotEditResponse
from app.services import workflow_service


logger = get_logger("service.copilot")


async def edit_workflow_with_copilot(
    session: AsyncSession,
    workflow_id: str,
    request: WorkflowCopilotEditRequest,
    *,
    model_config=None,
    progress_callback=None,
) -> WorkflowCopilotEditResponse:
    workflow = await workflow_service.get_workflow_db(session, workflow_id)
    if not workflow:
        raise ValueError(f"工作流 {workflow_id} 不存在")

    conversation_repo = ConversationRepository(session)
    conversation = (
        await conversation_repo.get(request.conversation_id)
        if request.conversation_id
        else await conversation_repo.get_or_create_default(workflow_id, title="工作流助手")
    )
    if not conversation or conversation.workflow_id != workflow_id:
        raise ValueError("会话不存在或不属于当前工作流")

    await conversation_repo.add_message(
        conversation,
        role="user",
        content=request.prompt,
        metadata={"source": "workflow_copilot_edit"},
    )

    registry = create_default_agent_tool_registry()
    system_prompt, prompt_meta = build_workflow_copilot_system_prompt(registry)
    user_message, context_meta = build_workflow_copilot_user_message(workflow, request.prompt)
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
        "Workflow copilot request start: workflow=%s conversation=%s apply=%s maxSteps=%d promptMeta=%s contextMeta=%s userPrompt=%s",
        workflow_id,
        conversation.id,
        request.apply,
        request.max_steps,
        safe_log_preview(prompt_meta, limit=1200),
        safe_log_preview(context_meta, limit=1200),
        safe_log_preview(request.prompt, limit=500),
    )

    runtime_request = AgentRuntimeRunRequest(
        workflowId=workflow_id,
        messages=[
            AgentRuntimeMessage(role="system", content=system_prompt),
            AgentRuntimeMessage(role="user", content=user_message),
        ],
        tools=[],
        maxSteps=request.max_steps,
    )
    runtime_response = await AgentRuntime().run(
        runtime_request,
        model_config=model_config,
        session=session,
        progress_callback=progress_callback,
    )
    workflow_diff = _merge_workflow_diffs([call.result.get("workflowDiff", {}) for call in runtime_response.tool_calls])
    updated_workflow = await workflow_service.get_workflow_db(session, workflow_id)

    # 如果工作流名称是通用名称，根据用户 prompt 更新为有意义的名称
    if updated_workflow and updated_workflow.get("name") in ("空白工作流", "智能工作流", "未命名工作流"):
        new_name = workflow_service._infer_workflow_name(request.prompt)
        updated_workflow["name"] = new_name
        await workflow_service.save_workflow_db(session, updated_workflow)

    logger.info(
        "Workflow copilot request finished: workflow=%s conversation=%s status=%s toolCalls=%d errors=%d workflowDiff=%s response=%s",
        workflow_id,
        conversation.id,
        runtime_response.status,
        len(runtime_response.tool_calls or []),
        len(runtime_response.errors or []),
        safe_log_preview(workflow_diff, limit=1200),
        safe_log_preview(runtime_response.model_dump(by_alias=True), limit=1800),
    )

    content = _build_assistant_content(runtime_response.content, runtime_response.tool_calls, runtime_response.errors)
    await conversation_repo.add_message(
        conversation,
        role="assistant",
        content=content,
        tool_calls=[call.model_dump(by_alias=True) for call in runtime_response.tool_calls],
        workflow_diff=workflow_diff,
        metadata={
            "source": "workflow_copilot_edit",
            "status": runtime_response.status,
            "tokens": runtime_response.tokens,
            "toolCallCount": len(runtime_response.tool_calls or []),
            "promptMeta": prompt_meta,
            "contextMeta": context_meta,
        },
    )

    return WorkflowCopilotEditResponse(
        workflowId=workflow_id,
        conversationId=conversation.id,
        content=content,
        status=runtime_response.status,
        toolCalls=runtime_response.tool_calls,
        workflowDiff=workflow_diff,
        workflow=updated_workflow,
        errors=runtime_response.errors,
    )


def _merge_workflow_diffs(diffs: list[dict[str, Any]]) -> dict[str, Any]:
    merged: dict[str, Any] = {
        "addedNodes": [],
        "updatedNodes": [],
        "removedNodeIds": [],
        "addedEdges": [],
        "updatedEdges": [],
        "removedEdgeIds": [],
    }
    workflow_id = None
    for diff in diffs:
        if not diff:
            continue
        workflow_id = workflow_id or diff.get("workflowId")
        for key in merged:
            value = diff.get(key) or []
            if isinstance(value, list):
                merged[key].extend(value)
    if workflow_id:
        merged["workflowId"] = workflow_id
    return merged


def _build_assistant_content(content: str, tool_calls: list[Any], errors: list[str]) -> str:
    if errors:
        return f"修改失败：{errors[0]}"
    changed = [call for call in tool_calls if (call.result or {}).get("workflowDiff")]
    if changed:
        summaries = [str((call.result or {}).get("summary") or call.name) for call in changed]
        return "已完成：" + "；".join(summaries)
    return content or "我已查看当前工作流，暂未做结构修改。"
