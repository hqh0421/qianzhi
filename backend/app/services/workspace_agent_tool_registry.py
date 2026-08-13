from __future__ import annotations

from app.core.agent.dynamic_tools.registry_provider import load_agent_tool_registry
from app.services.agent_definition_resolver import ResolvedAgentDefinition
from app.services.workflow_tool_service import WorkflowToolService


async def load_workspace_agent_tool_registry(
    *, session, workspace_id: str, actor_user_id: str | None,
    resolved: ResolvedAgentDefinition,
):
    """Load normal tools and overwrite Workflow Tools with revision-pinned definitions."""
    registry = await load_agent_tool_registry(
        session=session, workspace_id=workspace_id, actor_user_id=actor_user_id,
    )
    service = WorkflowToolService(session)
    for binding in resolved.workflow_tools:
        tool = await service.get_by_id(workspace_id, binding["workflowToolId"])
        if tool is None:
            raise ValueError("智能体绑定的 Workflow Tool 已不存在")
        definition = service.build_tool_definition(
            tool,
            revision_id=binding["revisionId"],
            registry_name_override=binding["registryName"],
        )
        if definition.name != binding["registryName"]:
            raise ValueError("智能体绑定的 Workflow Tool 标识已变化")
        registry.register(definition)
    return registry
