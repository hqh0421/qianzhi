from types import SimpleNamespace

from app.schemas.agent_runtime import AgentRuntimeToolCall
from app.services.workspace_agent.payload import (
    build_workspace_agent_system_prompt,
    extract_skill_execution_metadata,
)


def test_workspace_prompt_exposes_lightweight_enabled_skill_catalog() -> None:
    skills = [
        SimpleNamespace(
            name="stock-monitor",
            description="查询股票行情并在相关请求中触发",
            version="1.2.0",
            enabled=True,
        ),
        SimpleNamespace(
            name="disabled-skill",
            description="不应出现",
            version="",
            enabled=False,
        ),
    ]

    prompt, metadata = build_workspace_agent_system_prompt("workspace-1", skills)

    assert '<skill name="stock-monitor" version="1.2.0">' in prompt
    assert "查询股票行情并在相关请求中触发" in prompt
    assert "disabled-skill" not in prompt
    assert "完整指令" in prompt
    assert metadata["skillCatalogCount"] == 1
    assert metadata["skillCatalogNames"] == ["stock-monitor"]


def test_workspace_prompt_escapes_untrusted_skill_metadata() -> None:
    skill = SimpleNamespace(
        name='unsafe"name',
        description="<do-not-inject>",
        version="",
        enabled=True,
    )

    prompt, _ = build_workspace_agent_system_prompt("workspace-1", [skill])

    assert 'name="unsafe&quot;name"' in prompt
    assert "&lt;do-not-inject&gt;" in prompt
    assert "<do-not-inject>" not in prompt


def test_skill_execution_metadata_is_derived_from_successful_tool_results() -> None:
    calls = [
        AgentRuntimeToolCall(
            name="load_user_skill",
            arguments={"skill_name": "stock-monitor"},
            result={
                "ok": True,
                "data": {"skillName": "stock-monitor", "version": "1.2.0"},
            },
        ),
        AgentRuntimeToolCall(
            name="research",
            arguments={"task": "查询行情"},
            result={"ok": True, "data": {}},
        ),
    ]

    metadata = extract_skill_execution_metadata(calls)

    assert metadata["selectedSkill"] == "stock-monitor"
    assert metadata["loadedSkills"] == ["stock-monitor"]
    assert metadata["skillExecutions"] == [
        {
            "action": "load_user_skill",
            "skillName": "stock-monitor",
            "skillVersion": "1.2.0",
            "ok": True,
        }
    ]
