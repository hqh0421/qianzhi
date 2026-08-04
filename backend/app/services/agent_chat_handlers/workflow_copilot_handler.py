"""Workflow-copilot handler for the generic agent chat dispatcher."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.abort import AbortSignal
from app.schemas.agent_chat import AgentChatRequest, AgentChatResponse
from app.schemas.agent_session import AgentSurface
from app.schemas.copilot import WorkflowCopilotEditRequest
from app.services import copilot_service
from app.services.agent_branch_resolver import AgentBranch

AgentChatHandler = Callable[
    [AsyncSession, AgentBranch, AgentChatRequest, Any | None, Any | None],
    Awaitable[AgentChatResponse],
]


async def handle_workflow_copilot_chat(
    session: AsyncSession,
    branch: AgentBranch,
    request: AgentChatRequest,
    model_config: Any | None = None,
    progress_callback=None,
    *,
    abort_signal: AbortSignal | None = None,
    trusted_actor_id: str | None = None,
) -> AgentChatResponse:
    """Execute the workflow-copilot branch through the legacy facade."""

    workflow_result = await copilot_service.edit_workflow_with_copilot(
        session,
        branch.workflow_id or "",
        WorkflowCopilotEditRequest(
            prompt=request.prompt,
            conversationId=request.conversation_id,
            apply=request.apply,
            dryRun=request.dry_run,
            maxSteps=request.max_steps,
            workspaceId=branch.workspace_id,
        ),
        model_config=model_config,
        progress_callback=progress_callback,
        abort_signal=abort_signal,
        trusted_actor_id=trusted_actor_id,
    )
    return AgentChatResponse(
        surface=branch.surface,
        workflowId=workflow_result.workflow_id,
        workspaceId=branch.workspace_id,
        conversationId=workflow_result.conversation_id,
        content=workflow_result.content,
        status=workflow_result.status,
        toolCalls=workflow_result.tool_calls,
        workflowDiff=workflow_result.workflow_diff,
        workflow=workflow_result.workflow,
        workflowPreviewId=workflow_result.workflow_preview_id,
        workflowPreview=workflow_result.workflow_preview,
        errors=workflow_result.errors,
    )


def build_agent_chat_handler_registry() -> dict[AgentSurface, AgentChatHandler]:
    """Build the current surface -> handler registry."""

    return {
        "workflow_copilot": handle_workflow_copilot_chat,
    }
