from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.subagent import run_subagent
from app.repositories.conversation_repository import ConversationRepository
from app.schemas.agent_registry import WorkspaceAgentRunResponse
from app.services.agent_definition_resolver import AgentDefinitionResolver
from app.services.agent_definition_resolver import ResolvedAgentDefinition, draft_spec_v1_to_subagent_definition
from app.services.workspace_agent_catalog_service import WorkspaceAgentCatalogService, normalize_agent_draft_spec
from app.services.workspace_agent_tool_registry import load_workspace_agent_tool_registry


class WorkspaceAgentRunService:
    """Run one immutable published workspace-agent revision in its own conversation."""

    def __init__(self, session: AsyncSession):
        self._session = session
        self._conversations = ConversationRepository(session)

    async def run(
        self,
        *,
        workspace_id: str,
        agent_id: str,
        prompt: str,
        model_config: Any,
        actor_user_id: str | None,
        conversation_id: str | None = None,
        approved_tool_call_keys: set[str] | None = None,
        resume_snapshot: dict[str, Any] | None = None,
        trial: bool = False,
    ) -> WorkspaceAgentRunResponse:
        if trial:
            catalog = WorkspaceAgentCatalogService(self._session)
            agent_row = await catalog.get_agent(workspace_id, agent_id)
            if agent_row.status == "disabled":
                raise ValueError("已停用的智能体不能试运行")
            spec = normalize_agent_draft_spec(agent_row.draft_spec or {})
            spec["resolvedWorkflowTools"] = await catalog._resolve_workflow_refs(workspace_id, spec["workflowRefs"])
            resolved = ResolvedAgentDefinition(
                draft_spec_v1_to_subagent_definition(spec, runtime_name=f"workspace_agent_{agent_id}_trial"),
                "workspace_trial", agent_id=agent_id, revision=agent_row.revision,
                workflow_tools=tuple(spec["resolvedWorkflowTools"]),
            )
        else:
            resolved = await AgentDefinitionResolver(self._session).resolve_current_published(
                workspace_id=workspace_id,
                agent_id=agent_id,
            )
        surface = "user_agent_trial" if trial else "user_agent"
        if conversation_id:
            conversation = await self._conversations.get(conversation_id, workspace_id)
            if (
                conversation is None
                or conversation.surface != surface
                or conversation.scope_type != "workspace_agent"
                or conversation.scope_id != agent_id
            ):
                raise ValueError("会话不存在或不属于当前智能体")
        else:
            conversation = await self._conversations.create(
                surface=surface,
                scope_type="workspace_agent",
                scope_id=agent_id,
                workspace_id=workspace_id,
                user_id=actor_user_id,
                title=resolved.definition.description[:200],
            )

        task = prompt
        if resume_snapshot is None:
            history = await self._conversations.list_messages(conversation.id, workspace_id, limit=20)
            transcript = [
                f"{('用户' if row.role == 'user' else '智能体')}：{row.content}"
                for row in history
                if row.role in {"user", "assistant"} and row.content
            ]
            if transcript:
                task = "以下是本会话最近的上下文：\n" + "\n".join(transcript) + "\n\n用户的新消息：\n" + prompt
            await self._conversations.add_message(conversation, role="user", content=prompt)

        registry = await load_workspace_agent_tool_registry(
            session=self._session,
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            resolved=resolved,
        )
        result = await run_subagent(
            resolved.definition,
            task,
            tool_registry=registry.filtered(set(resolved.definition.tools)),
            model_name=model_config.model if model_config else "mock-agent",
            model_config=model_config,
            workspace_id=workspace_id,
            session=self._session,
            approval_mode="risk_only",
            approved_tool_call_keys=approved_tool_call_keys,
            resume_snapshot=resume_snapshot,
        )
        status = "approval_required" if result.approval_required else "succeeded" if result.ok else "failed"
        if not result.approval_required:
            await self._conversations.add_message(
                conversation,
                role="assistant",
                content=result.content,
                tool_calls=result.tool_calls,
                metadata={"agentId": agent_id, "agentRevision": resolved.revision, "errors": result.errors},
            )
        return WorkspaceAgentRunResponse(
            agentId=agent_id,
            revision=resolved.revision or 0,
            conversationId=conversation.id,
            content=result.content,
            status=status,
            toolCalls=result.tool_calls,
            errors=result.errors,
            approvalRequests=result.approval_requests,
            resumeSnapshot=result.resume_snapshot,
        )
