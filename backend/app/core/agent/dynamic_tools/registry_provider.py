from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.dynamic_tools.service import DynamicToolService
from app.core.agent.tools.browser import register_browser_tools
from app.core.agent.tools.edit_workflow import register_edit_workflow_tool
from app.core.agent.tools.file_parser import register_file_parser_tools
from app.core.agent.tools.knowledge import register_knowledge_tools
from app.core.agent.tools.registry import AgentToolRegistry
from app.core.agent.tools.workflow import register_workflow_tools


def create_static_agent_tool_registry() -> AgentToolRegistry:
    registry = AgentToolRegistry()
    register_workflow_tools(registry)
    register_edit_workflow_tool(registry)
    register_browser_tools(registry)
    register_knowledge_tools(registry)
    register_file_parser_tools(registry)
    return registry


async def load_agent_tool_registry(
    session: AsyncSession | None = None,
    *,
    workspace_id: str | None = None,
) -> AgentToolRegistry:
    registry = create_static_agent_tool_registry()
    if session is None:
        return registry
    service = DynamicToolService(session)
    for tool in await service.list_tools(workspace_id=workspace_id, enabled_only=True):
        registry.register(service.build_tool_definition(tool))
    return registry
