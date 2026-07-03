"""Generic agent chat orchestration service.

This module keeps the external contract stable while delegating surface-specific
execution to branch handlers, matching Sim's "unified entry + branch handler"
shape without changing frontend call sites.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.abort import AbortSignal
from app.libs.logging import get_logger
from app.schemas.agent_chat import AgentChatRequest, AgentChatResponse
from app.services.agent_branch_resolver import resolve_agent_branch
from app.services.agent_chat_handlers import build_agent_chat_handler_registry

logger = get_logger("service.agent_chat")
HANDLERS = build_agent_chat_handler_registry()


async def execute_agent_chat(
    session: AsyncSession,
    request: AgentChatRequest,
    *,
    model_config: Any | None = None,
    progress_callback=None,
    abort_signal: AbortSignal | None = None,
) -> AgentChatResponse:
    """Execute a branch-aware agent chat request."""

    branch = resolve_agent_branch(
        surface=request.surface,
        workflow_id=request.workflow_id,
        workspace_id=request.workspace_id,
    )
    logger.info(
        "Agent chat start: surface=%s scopeType=%s scopeId=%s conversation=%s maxSteps=%d",
        branch.surface,
        branch.scope_type,
        branch.scope_id or "-",
        request.conversation_id or "-",
        request.max_steps,
    )

    handler = HANDLERS.get(branch.surface)
    if not handler:
        raise ValueError(f"当前 surface 暂未接入: {branch.surface}")

    return await handler(
        session,
        branch,
        request,
        model_config,
        progress_callback,
        abort_signal=abort_signal,
    )
