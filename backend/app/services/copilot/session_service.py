"""Workflow Copilot conversation/session helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import Conversation, ConversationMessage
from app.repositories.conversation_repository import ConversationRepository
from app.schemas.agent_runtime import AgentRuntimeMessage
from app.services.agent_session_service import resolve_agent_session

COPILOT_HISTORY_TURNS = 10
COPILOT_HISTORY_MESSAGE_LIMIT = 40  # 获取更多历史，用于压缩判断


@dataclass(slots=True)
class WorkflowCopilotSessionContext:
    """Conversation context resolved for a workflow-scoped Copilot turn."""

    repository: ConversationRepository
    conversation: Conversation
    history_messages: list[AgentRuntimeMessage]

    @property
    def session_id(self) -> str:
        return self.conversation.id


async def resolve_workflow_copilot_session(
    session: AsyncSession,
    *,
    workflow_id: str,
    workspace_id: str,
    conversation_id: str | None,
    user_prompt: str,
    model_config: Any | None = None,
) -> WorkflowCopilotSessionContext:
    """Resolve the active conversation and persist the incoming user turn."""

    agent_session = await resolve_agent_session(
        session,
        surface="workflow_copilot",
        workflow_id=workflow_id,
        workspace_id=workspace_id,
        conversation_id=conversation_id,
        title="工作流助手",
        create_new_on_missing_id=True,
    )

    await agent_session.repository.add_message(
        agent_session.conversation,
        role="user",
        content=user_prompt,
        metadata={"source": "workflow_copilot_edit"},
    )
    history_rows = await agent_session.repository.list_messages(
        agent_session.conversation.id,
        workspace_id,
        limit=COPILOT_HISTORY_MESSAGE_LIMIT + 1,
    )

    # 使用上下文压缩服务
    from app.services.context_compression_service import compress_if_needed
    history_messages = await compress_if_needed(
        session,
        agent_session.conversation,
        history_rows[:-1],
        model_config,
    )

    return WorkflowCopilotSessionContext(
        repository=agent_session.repository,
        conversation=agent_session.conversation,
        history_messages=history_messages,
    )


def build_history_messages(rows: list[ConversationMessage]) -> list[AgentRuntimeMessage]:
    """Project persisted conversation rows into runtime history messages."""

    messages: list[AgentRuntimeMessage] = []
    for row in rows:
        if row.role not in {"user", "assistant", "system"}:
            continue
        content = (row.content or "").strip()
        if not content:
            continue
        messages.append(AgentRuntimeMessage(role=row.role, content=content))
    return messages
