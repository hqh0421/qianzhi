from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.dynamic_tools.service import DynamicToolService
from app.core.agent.tools.browser import register_browser_tools
from app.core.agent.tools.discovery import register_discovery_tools
from app.core.agent.tools.dynamic_web import register_dynamic_web_tools
from app.core.agent.tools.edit_workflow import register_edit_workflow_tool
from app.core.agent.tools.file import (
    register_file_analyze_docx_template_tool,
    register_file_append_tool,
    register_file_compress_tool,
    register_file_create_folder_tool,
    register_file_decompress_tool,
    register_file_delete_tool,
    register_file_fetch_tool,
    register_file_generate_docx_tool,
    register_file_get_content_tool,
    register_file_list_tool,
    register_file_manage_sharing_tool,
    register_file_move_tool,
    register_file_patch_tool,
    register_file_read_tool,
    register_file_rename_tool,
    register_file_write_tool,
)
from app.core.agent.tools.knowledge import register_knowledge_tools
from app.core.agent.tools.registry import AgentToolRegistry
from app.core.agent.tools.table import register_table_tools
from app.core.agent.tools.web_fetch import register_web_fetch_tools
from app.core.agent.tools.web_retrieval import register_web_retrieval_tools
from app.core.agent.tools.web_search import register_web_search_tools
from app.core.agent.tools.workflow import register_workflow_tools
from app.services.workflow_tool_service import WorkflowToolService
from app.services.workspace_mcp_service import WorkspaceMcpService
from app.services.workspace_skill_service import WorkspaceSkillService


def create_static_agent_tool_registry() -> AgentToolRegistry:
    registry = AgentToolRegistry()
    register_workflow_tools(registry)
    register_edit_workflow_tool(registry)
    register_file_read_tool(registry)
    register_file_get_content_tool(registry)
    register_file_write_tool(registry)
    register_file_fetch_tool(registry)
    register_file_generate_docx_tool(registry)
    register_file_analyze_docx_template_tool(registry)
    register_file_append_tool(registry)
    register_file_compress_tool(registry)
    register_file_decompress_tool(registry)
    register_file_manage_sharing_tool(registry)
    register_file_rename_tool(registry)
    register_file_delete_tool(registry)
    register_file_move_tool(registry)
    register_file_list_tool(registry)
    register_file_create_folder_tool(registry)
    register_file_patch_tool(registry)
    register_browser_tools(registry)
    register_dynamic_web_tools(registry)
    register_web_search_tools(registry)
    register_web_fetch_tools(registry)
    register_web_retrieval_tools(registry)
    register_knowledge_tools(registry)
    register_table_tools(registry)
    register_discovery_tools(registry)
    return registry


async def load_agent_tool_registry(
    session: AsyncSession | None = None,
    *,
    workspace_id: str | None = None,
    actor_user_id: str | None = None,
) -> AgentToolRegistry:
    registry = create_static_agent_tool_registry()
    if session is None:
        return registry

    if workspace_id:
        skill_service = WorkspaceSkillService(session)
        enabled_skills = await skill_service.list_skills(workspace_id, enabled_only=True)
        skill_tool = skill_service.build_load_tool(
            workspace_id,
            enabled_skills,
        )
        if skill_tool:
            registry.register(skill_tool)
        run_skill_tool = skill_service.build_run_tool(
            workspace_id,
            enabled_skills,
        )
        if run_skill_tool:
            registry.register(run_skill_tool)
        create_skill_tool = skill_service.build_create_tool(
            workspace_id,
            enabled_skills,
        )
        if create_skill_tool:
            registry.register(create_skill_tool)
        inspect_skill_tool = skill_service.build_inspect_tool(
            workspace_id,
            enabled_skills,
        )
        if inspect_skill_tool:
            registry.register(inspect_skill_tool)

        mcp_service = WorkspaceMcpService(session)
        for mcp_tool, mcp_server in await mcp_service.list_tools(workspace_id, enabled_only=True):
            registry.register(mcp_service.build_tool_definition(mcp_tool, mcp_server))

        if actor_user_id:
            from app.services.integration_action_binding_service import IntegrationActionBindingService

            for tool in await IntegrationActionBindingService(session).build_agent_tools(workspace_id, actor_user_id):
                registry.register(tool)

        # Test doubles and non-database registries do not have SQLAlchemy result semantics.
        if isinstance(session, AsyncSession):
            workflow_tool_service = WorkflowToolService(session)
            for workflow_tool in await workflow_tool_service.list_tools(workspace_id, enabled_only=True):
                registry.register(workflow_tool_service.build_tool_definition(workflow_tool))

    service = DynamicToolService(session)
    for tool in await service.list_tools(workspace_id=workspace_id, enabled_only=True):
        registry.register(service.build_tool_definition(tool))
    return registry
