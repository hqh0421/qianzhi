import unittest

from app.core.agent.agents import create_default_subagent_registry
from app.core.agent.dynamic_tools.registry_provider import create_static_agent_tool_registry
from app.core.agent.runtime import _build_subagent_tool_registry
from app.core.agent.subagent import SubAgentDefinition, SubAgentRegistry
from app.core.agent.tool_catalog import is_deferred_for_main_agent
from app.core.agent.tools.knowledge import KnowledgeSearchInput
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolRegistry
from app.schemas.model import BaseSchema
from app.services.agent_profiles.super_agent_profile import (
    build_default_super_agent_system_prompt,
    get_default_super_agent_allowed_tool_names,
)


class _EmptyInput(BaseSchema):
    pass


async def _noop_executor(payload, session):
    raise AssertionError("executor should not be called")


def _tool(name: str, *, service: str | None = None, dynamic: bool = False) -> AgentToolDefinition:
    return AgentToolDefinition(
        name=name,
        title=name,
        description=name,
        category=service or "test",
        service=service,
        input_model=_EmptyInput,
        executor=_noop_executor,
        params={"dynamic": True} if dynamic else {},
    )


class SuperAgentToolPolicyTests(unittest.TestCase):
    def test_default_subagents_have_scoped_and_registered_tools(self):
        definitions = {definition.name: definition for definition in create_default_subagent_registry().list()}
        registry_names = {tool.name for tool in create_static_agent_tool_registry().list()}

        self.assertEqual(
            definitions["research"].tools,
            [
                "web_search",
                "web_fetch",
                "web_site_search",
                "browser_network_discover",
                "web_api_fetch",
                "browser_use_extract",
            ],
        )
        self.assertTrue(
            {
                "list_workflows",
                "run_workflow",
                "list_workflow_runs",
                "get_workflow_run_trace",
            }.issubset(definitions["workflow"].tools)
        )
        self.assertTrue(set(definitions["research"].tools).issubset(registry_names))
        self.assertTrue(set(definitions["workflow"].tools).issubset(registry_names))

    def test_builtin_agent_and_tool_descriptions_are_chinese(self):
        definitions = create_default_subagent_registry().list()
        registry = create_static_agent_tool_registry()

        for definition in definitions:
            self.assertRegex(definition.description, r"[\u4e00-\u9fff]")
            self.assertRegex(definition.system_prompt, r"[\u4e00-\u9fff]")
        for tool_name in ("list_workflows", "run_workflow", "web_search", "table", "search_tools"):
            tool = registry.get(tool_name)
            self.assertIsNotNone(tool)
            self.assertRegex(tool.title, r"[\u4e00-\u9fff]")
            self.assertRegex(tool.description, r"[\u4e00-\u9fff]")

    def test_knowledge_search_requires_workspace_context_in_schema(self):
        payload = KnowledgeSearchInput.model_validate(
            {"knowledgeBaseId": "kb-1", "workspaceId": "workspace-1", "query": "test"}
        ).model_dump()

        self.assertEqual(payload["workspace_id"], "workspace-1")

    def test_subagent_tool_view_is_independent_from_main_agent_allowlist(self):
        registry = AgentToolRegistry()
        registry.register(_tool("workflow"))
        registry.register(_tool("knowledge"))
        registry.register(_tool("edit_workflow"))
        registry.register(_tool("knowledge_search"))
        registry.register(_tool("file_delete"))

        subagents = SubAgentRegistry()
        subagents.register(
            SubAgentDefinition(
                name="workflow",
                description="test",
                system_prompt="test",
                tools=["edit_workflow"],
            )
        )

        # The equivalent main-agent view for a request that only delegates to
        # workflow deliberately contains no internal child tools.
        main_agent_view = registry.filtered({"workflow"})
        child_agent_view = _build_subagent_tool_registry(registry, subagents)

        self.assertEqual([tool.name for tool in main_agent_view.list()], ["workflow"])
        self.assertEqual([tool.name for tool in child_agent_view.list()], ["edit_workflow"])

    def test_profile_includes_workspace_skill_and_required_deferred_tools(self):
        allowed = get_default_super_agent_allowed_tool_names()

        self.assertTrue(
            {
                "create_workspace_skill",
                "inspect_workspace_skill",
                "load_user_skill",
                "file_fetch",
                "file_compress",
                "file_decompress",
                "file_manage_sharing",
                "browser_use_run_task",
                "browser_use_extract",
                "browser_use_screenshot",
                "browser_network_discover",
                "web_api_fetch",
                "web_site_search",
                "research",
            }.issubset(allowed)
        )

    def test_profile_routes_skill_creation_to_verified_creator(self):
        prompt = build_default_super_agent_system_prompt()

        self.assertIn("create_workspace_skill", prompt)
        self.assertIn("inspect_workspace_skill", prompt)
        self.assertIn("skill-creator", prompt)
        self.assertIn("export_only", prompt)

    def test_create_workspace_skill_is_available_without_deferred_loading(self):
        registry = AgentToolRegistry()
        registry.register(_tool("create_workspace_skill", service="skill-creator"))
        registry.register(_tool("inspect_workspace_skill", service="skill-creator"))

        self.assertFalse(is_deferred_for_main_agent(registry.get("create_workspace_skill")))
        self.assertFalse(is_deferred_for_main_agent(registry.get("inspect_workspace_skill")))

    def test_workspace_skill_mcp_and_dynamic_tools_are_deferred(self):
        registry = AgentToolRegistry()
        registry.register(_tool("load_user_skill", service="skill"))
        registry.register(_tool("mcp-server-tool", service="mcp"))
        registry.register(_tool("workspace-dynamic-tool", dynamic=True))
        registry.register(_tool("file_compress"))
        registry.register(_tool("browser_use_extract"))
        registry.register(_tool("browser_network_discover"))

        deferred_names = {
            tool.name for tool in registry.list() if is_deferred_for_main_agent(tool)
        }

        self.assertEqual(
            deferred_names,
            {
                "load_user_skill",
                "mcp-server-tool",
                "workspace-dynamic-tool",
                "file_compress",
                "browser_use_extract",
                "browser_network_discover",
            },
        )


if __name__ == "__main__":
    unittest.main()
