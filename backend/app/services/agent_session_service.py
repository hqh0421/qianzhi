"""Generic agent session service."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import Conversation
from app.repositories.conversation_repository import ConversationRepository
from app.schemas.agent_session import AgentSessionInfo, AgentSurface
from app.services.agent_branch_resolver import AgentBranch, resolve_agent_branch


@dataclass(slots=True)
class AgentSessionContext:
    branch: AgentBranch
    conversation: Conversation
    repository: ConversationRepository

    def to_info(self) -> AgentSessionInfo:
        return AgentSessionInfo(
            sessionId=self.conversation.id,
            surface=self.branch.surface,
            scopeType=self.branch.scope_type,
            scopeId=self.branch.scope_id,
            workflowId=self.branch.workflow_id,
            workspaceId=self.branch.workspace_id,
            title=self.conversation.title or "",
        )


async def resolve_agent_session(
    session: AsyncSession,
    *,
    surface: AgentSurface,
    workflow_id: str | None,
    workspace_id: str | None,
    conversation_id: str | None,
    title: str | None = None,
    create_new_on_missing_id: bool = False,
) -> AgentSessionContext:
    """Resolve a branch-aware session row for agent requests."""

    branch = resolve_agent_branch(
        surface=surface,
        workflow_id=workflow_id,
        workspace_id=workspace_id,
    )
    if not branch.workspace_id:
        raise ValueError("缺少工作区上下文")
    repository = ConversationRepository(session)

    if conversation_id:
        conversation = await repository.get(conversation_id, branch.workspace_id)
    elif create_new_on_missing_id:
        conversation = await repository.create(
            surface=branch.surface,
            scope_type=branch.scope_type,
            scope_id=branch.scope_id or "",
            workflow_id=branch.workflow_id,
            workspace_id=branch.workspace_id,
            title=title or _default_title(branch.surface),
        )
    else:
        conversation = await repository.get_or_create_default(
            surface=branch.surface,
            scope_type=branch.scope_type,
            scope_id=branch.scope_id or "",
            workflow_id=branch.workflow_id,
            workspace_id=branch.workspace_id,
            title=title or _default_title(branch.surface),
        )
    if not conversation:
        raise ValueError("会话不存在")
    if (
        conversation.workspace_id != branch.workspace_id
        or conversation.surface != branch.surface
        or conversation.scope_type != branch.scope_type
        or conversation.scope_id != (branch.scope_id or "")
    ):
        raise ValueError("会话不存在或不属于当前 agent scope")

    return AgentSessionContext(
        branch=branch,
        conversation=conversation,
        repository=repository,
    )


def _default_title(surface: AgentSurface) -> str:
    if surface == "workflow_copilot":
        return "工作流助手"
    if surface == "workspace_agent":
        return "工作区助手"
    if surface == "file_agent":
        return "文件助手"
    if surface == "knowledge_agent":
        return "知识库助手"
    return "新对话"
