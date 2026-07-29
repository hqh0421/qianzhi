"""Runtime wrapper for the workspace super-agent entrypoint."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.abort import AbortSignal
from app.core.agent.runtime import AgentRuntime
from app.libs.logging import get_logger
from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunRequest, AgentRuntimeRunResponse
from app.services.workspace_agent.step_budget import resolve_workspace_agent_max_steps
from app.services.workspace_agent.tool_policy import build_workspace_agent_tool_configs

logger = get_logger("service.workspace_agent.runtime")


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
    approval_mode: str = "risk_only",
    approved_tool_call_keys: set[str] | None = None,
    approval_id: str | None = None,
) -> AgentRuntimeRunResponse:
    effective_max_steps = resolve_workspace_agent_max_steps(user_message, max_steps)
    if effective_max_steps != max_steps:
        logger.info(
            "Workspace agent maxSteps adjusted: requested=%d effective=%d",
            max_steps,
            effective_max_steps,
        )
    runtime_request = AgentRuntimeRunRequest(
        workspaceId=workspace_id,
        conversationId=conversation_id,
        messages=[
            AgentRuntimeMessage(role="system", content=system_prompt),
            *history_messages,
            AgentRuntimeMessage(role="user", content=user_message),
        ],
        tools=build_workspace_agent_tool_configs(),
        maxSteps=effective_max_steps,
        executionMode="react",
        approvalMode=approval_mode,
        approvedToolCallKeys=approved_tool_call_keys or set(),
    )
    return await AgentRuntime().run(
        runtime_request,
        model_config=model_config,
        session=session,
        progress_callback=progress_callback,
        abort_signal=abort_signal,
        approval_state_id=approval_id,
    )
