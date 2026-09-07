"""Workflow Copilot runtime execution helpers."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.abort import AbortSignal
from app.core.agent.runtime import AgentRuntime
from app.db.session_factory import session_factory
from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunRequest


async def run_workflow_copilot_runtime(
    *,
    workflow_id: str,
    workspace_id: str | None = None,
    system_prompt: str,
    history_messages: list[AgentRuntimeMessage],
    user_message: str,
    max_steps: int,
    model_config: Any | None = None,
    session: AsyncSession | None = None,
    progress_callback=None,
    abort_signal: AbortSignal | None = None,
    dry_run: bool = False,
    initial_workflow_preview: dict[str, Any] | None = None,
    initial_block_id_mapping: dict[str, str] | None = None,
    trusted_actor_id: str | None = None,
):
    """Execute the generic AgentRuntime for a workflow-copilot turn."""

    runtime_request = AgentRuntimeRunRequest(
        workflowId=workflow_id,
        workspaceId=workspace_id,
        messages=[
            AgentRuntimeMessage(role="system", content=system_prompt),
            *history_messages,
            AgentRuntimeMessage(role="user", content=user_message),
        ],
        tools=[],
        maxSteps=max_steps,
        dryRun=dry_run,
    )
    return await AgentRuntime().run(
        runtime_request,
        model_config=model_config,
        session=session,
        subagent_session_factory=session_factory.create_session,
        progress_callback=progress_callback,
        abort_signal=abort_signal,
        initial_workflow_preview=initial_workflow_preview,
        initial_block_id_mapping=initial_block_id_mapping,
        # Workflow Copilot edit mode is an explicit authorization to edit the
        # selected workflow. Other risky tools keep their normal approval gate.
        preapproved_tool_names={"edit_workflow"},
        trusted_actor_id=trusted_actor_id,
    )
