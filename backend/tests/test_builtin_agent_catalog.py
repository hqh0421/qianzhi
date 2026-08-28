from app.core.agent.agents import create_default_subagent_registry
from app.services.builtin_agent_catalog_service import list_builtin_subagents


def test_builtin_agent_catalog_projects_real_runtime_definitions():
    definitions = {
        definition.name: definition
        for definition in create_default_subagent_registry().list()
    }
    items = list_builtin_subagents()

    assert [item["id"] for item in items] == [
        "workflow",
        "knowledge",
        "research",
        "rpa",
        "file",
        "data",
        "skill",
    ]
    assert {item["id"] for item in items} == set(definitions)

    for item in items:
        definition = definitions[item["id"]]
        assert item["tool_names"] == definition.tools
        assert item["max_steps"] == definition.max_steps
        assert item["max_parallel_tools"] == definition.max_parallel_tools
        assert item["runtime_mode"] == "react"
        assert item["execution_strategy"] == "auto"
        assert item["can_run_standalone"] is False
        assert item["can_delegate"] is True
        assert "system_prompt" not in item
