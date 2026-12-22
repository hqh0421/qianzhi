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
from app.services.agent_event_store import PinnedRunCorrelation
from app.services.conversation_lock_service import (
    ConversationLockContext,
    ConversationLockError,
)

logger = get_logger("service.agent_chat")
HANDLERS = build_agent_chat_handler_registry()

CHAT_IDEMPOTENCY_UNSUPPORTED = "chat_idempotency_unsupported"


def validate_chat_idempotency_key(idempotency_key: str | None) -> None:
    """Reject client replay keys until the chat transaction has a durable ledger.

    The former process-local cache was not scoped to an authenticated actor,
    workspace or request fingerprint; it also stored the result before commit.
    Ignoring a provided key would let a caller silently execute a retry twice.
    Explicit rejection is therefore required at all chat entrypoints.
    """
    if idempotency_key is not None:
        raise ValueError(CHAT_IDEMPOTENCY_UNSUPPORTED)


async def execute_agent_chat(
    session: AsyncSession,
    request: AgentChatRequest,
    *,
    model_config: Any | None = None,
    progress_callback=None,
    abort_signal: AbortSignal | None = None,
    idempotency_key: str | None = None,
    trusted_actor_id: str | None = None,
    pinned_run: PinnedRunCorrelation | None = None,
) -> AgentChatResponse:
    """Execute a branch-aware agent chat request."""

    # Defense in depth for non-HTTP callers: no untrusted cache replay.
    validate_chat_idempotency_key(idempotency_key)

    branch = resolve_agent_branch(
        surface=request.surface,
        workflow_id=request.workflow_id,
        workspace_id=request.workspace_id,
    )

    # Resolve conversation_id if not provided (will be created by handler)
    conversation_id = request.conversation_id
    if not conversation_id:
        # Generate a temporary ID for locking purposes
        # The actual conversation will be created by the handler
        import uuid
        conversation_id = f"temp_{uuid.uuid4()}"

    logger.info(
        "Agent chat start: surface=%s scopeType=%s scopeId=%s conversation=%s maxSteps=%d",
        branch.surface,
        branch.scope_type,
        branch.scope_id or "-",
        conversation_id,
        request.max_steps,
    )

    handler = HANDLERS.get(branch.surface)
    if not handler:
        raise ValueError(f"当前 surface 暂未接入: {branch.surface}")
    if pinned_run is not None and branch.surface != "workspace_agent":
        raise ValueError("Pinned runs require the workspace Agent")

    # Acquire conversation lock to prevent concurrent execution
    try:
        async with ConversationLockContext(conversation_id):
            response = await handler(
                session,
                branch,
                request,
                model_config,
                progress_callback,
                abort_signal=abort_signal,
                trusted_actor_id=trusted_actor_id,
                **({"pinned_run": pinned_run} if pinned_run is not None else {}),
            )

            return response
    except ConversationLockError as e:
        logger.warning(
            "Agent chat rejected due to concurrent execution: conversation=%s",
            conversation_id,
        )
        raise ValueError(str(e)) from e
