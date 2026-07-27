import unittest

from app.core.agent.tool_catalog import is_deferred_for_main_agent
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
            },
        )


if __name__ == "__main__":
    unittest.main()
