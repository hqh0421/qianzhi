"""Runtime wrapper for the workspace super-agent entrypoint."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.abort import AbortSignal
from app.core.agent.runtime import AgentRuntime
from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunRequest, AgentRuntimeRunResponse
from app.services.workspace_agent.tool_policy import build_workspace_agent_tool_configs


async def run_workspace_agent_runtime(
    *,
    workspace_id: str | None,
    conversation_id: str | None,
    system_prompt: str,
    history_messages: list[AgentRuntimeMessage],
    user_message: str,
    max_steps: int,
    model_config: Any | None = None,
    session: AsyncSession | None = None,
    progress_callback=None,
    abort_signal: AbortSignal | None = None,
) -> AgentRuntimeRunResponse:
    runtime_request = AgentRuntimeRunRequest(
        workspaceId=workspace_id,
        conversationId=conversation_id,
        messages=[
            AgentRuntimeMessage(role="system", content=system_prompt),
            *history_messages,
            AgentRuntimeMessage(role="user", content=user_message),
        ],
        tools=build_workspace_agent_tool_configs(),
        maxSteps=max_steps,
    )
    return await AgentRuntime().run(
        runtime_request,
        model_config=model_config,
        session=session,
        progress_callback=progress_callback,
        abort_signal=abort_signal,
    )
