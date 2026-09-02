from types import SimpleNamespace

from pydantic import BaseModel

from app.core.agent.subagent_tooling import search_subagent_tools
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolRegistry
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
        SimpleNamespace(
            name="rpa-browser",
            description="RPA 子智能体私有操作手册",
            version="0.1.0",
            enabled=True,
        ),
    ]

    prompt, metadata = build_workspace_agent_system_prompt("workspace-1", skills)

    assert '<skill name="stock-monitor" version="1.2.0" trust="unverified" executable="false">' in prompt
    assert "查询股票行情并在相关请求中触发" in prompt
    assert "disabled-skill" not in prompt
    assert "rpa-browser" not in prompt
    assert "完整指令" in prompt
    assert "不得擅自创建" in prompt
    assert metadata["skillCatalogCount"] == 1
    assert metadata["skillCatalogNames"] == ["stock-monitor"]
    assert metadata["promptManifest"]["profileVersion"] == "v2"
    assert metadata["promptManifest"]["blockIds"] == [
        "workspace.super.base",
        "workspace.location",
        "workspace.identity",
        "workspace.skill_catalog",
    ]
    assert len(metadata["promptManifest"]["contentHash"]) == 64
    assert len(metadata["promptManifest"]["baseContentHash"]) == 64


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


def test_skill_tool_search_matches_individual_query_terms() -> None:
    class InputModel(BaseModel):
        skill_name: str

    async def executor(payload, session):  # pragma: no cover - schema-only fixture
        raise AssertionError("not executed")

    registry = AgentToolRegistry()
    registry.register(
        AgentToolDefinition(
            name="run_user_skill",
            title="Run User Skill",
            description="Run an executable workspace skill in the isolated Skill Runner.",
            category="skill",
            service="skill-runner",
            input_model=InputModel,
            executor=executor,
        )
    )

    result = search_subagent_tools(
        ["run_user_skill"],
        registry,
        {"query": "execute skill run 执行 运行"},
    )

    assert result.data["count"] == 1
    assert result.data["tools"][0]["name"] == "run_user_skill"
