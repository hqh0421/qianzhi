import json

import pytest

from app.core.agent.agents import create_default_subagent_registry
from app.core.agent.dynamic_tools.schema_builder import DynamicToolBaseInput
from app.core.agent.runtime import _attach_workflow_tools_to_subagent
from app.core.agent.subagent import SubAgentDefinition, SubAgentRegistry
from app.core.agent.tool_safety import requires_confirmation
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolRegistry
from app.services import workflow_service
from app.services.workflow_tool_service import compile_workflow_tool_contract, workflow_definition_hash


async def _noop(payload, session):  # pragma: no cover - registry fixture only
    raise AssertionError("not executed")


def _snapshot():
    return {
        "id": "wf_demo",
        "name": "Demo",
        "nodes": [
            {
                "id": "start",
                "type": "start",
                "config": {
                    "variables": [
                        {"id": "query", "type": "paragraph", "label": "问题", "required": True},
                        {"id": "limit", "type": "number", "label": "数量", "defaultValue": 3},
                    ]
                },
            },
            {"id": "api", "type": "api", "title": "外部 API", "config": {}},
            {
                "id": "end",
                "type": "end",
                "config": {"outputs": [{"variable": "answer", "value": "{{api.output}}"}]},
            },
        ],
        "edges": [],
        "settings": {},
    }


def test_compile_contract_from_start_and_end_nodes():
    contract = compile_workflow_tool_contract(_snapshot())
    assert contract["inputSchema"]["required"] == ["query"]
    assert contract["inputSchema"]["properties"]["limit"]["type"] == "number"
    assert contract["outputSchema"]["properties"] == {"answer": {"type": "string", "title": "answer"}}
    assert contract["riskSummary"]["requiresConfirmation"] is True
    assert contract["riskSummary"]["sideEffectNodes"][0]["id"] == "api"


def test_definition_hash_ignores_editor_timestamps():
    left = _snapshot()
    right = {**_snapshot(), "updatedAt": "tomorrow", "createdAt": "yesterday"}
    assert workflow_definition_hash(left) == workflow_definition_hash(right)


def test_published_workflow_tools_always_require_confirmation():
    assert requires_confirmation("workflow_tool_wf_demo", {"query": "hello"}) is True


def test_dynamic_workflow_tools_are_owned_by_workflow_subagent():
    tools = AgentToolRegistry()
    tools.register(
        AgentToolDefinition(
            name="workflow_tool_wf_demo",
            title="Demo",
            description="Demo",
            category="workflow_tool",
            input_model=DynamicToolBaseInput,
            executor=_noop,
            params={"workflowTool": True},
        )
    )
    subagents = SubAgentRegistry()
    subagents.register(
        SubAgentDefinition(
            name="workflow",
            description="",
            system_prompt="",
            tools=["run_workflow"],
        )
    )
    _attach_workflow_tools_to_subagent(tools, subagents)
    assert "workflow_tool_wf_demo" in subagents.get("workflow").tools
    assert "workflow_tool_catalog" in subagents.get("workflow").system_prompt
    assert "Demo" in subagents.get("workflow").description


def test_dynamic_workflow_tool_catalog_is_request_scoped():
    first = create_default_subagent_registry()
    second = create_default_subagent_registry()
    tools = AgentToolRegistry()
    tools.register(
        AgentToolDefinition(
            name="workflow_tool_private",
            title="私有流程",
            description="只属于第一个请求",
            category="workflow_tool",
            input_model=DynamicToolBaseInput,
            executor=_noop,
            params={"workflowTool": True},
        )
    )

    _attach_workflow_tools_to_subagent(tools, first)

    assert "workflow_tool_private" in first.get("workflow").tools
    assert "workflow_tool_private" not in second.get("workflow").tools
    assert "workflow_tool_catalog" not in second.get("workflow").system_prompt


@pytest.mark.asyncio
async def test_snapshot_execution_uses_typed_business_arguments():
    snapshot = {
        "id": "wf_snapshot",
        "name": "Snapshot",
        "nodes": [
            {
                "id": "start",
                "type": "start",
                "title": "开始",
                "config": {"variables": [{"id": "query", "type": "paragraph", "required": True}]},
                "enabled": True,
            },
            {
                "id": "end",
                "type": "end",
                "title": "结束",
                "config": {"outputs": [{"variable": "answer", "value": "{{start.query}}"}]},
                "enabled": True,
            },
        ],
        "edges": [{"id": "edge", "source": "start", "target": "end"}],
        "settings": {},
    }
    result = await workflow_service.run_workflow(
        "wf_snapshot",
        "raw input must not replace typed input",
        workspace_id="workspace-1",
        workflow_snapshot=snapshot,
        input_variables={"query": "typed value"},
    )
    assert result["status"] == "succeeded"
    assert json.loads(result["output"]) == {"answer": "typed value"}
    assert result["workflowHash"] == workflow_service.workflow_definition_hash(snapshot)


@pytest.mark.asyncio
async def test_run_hash_uses_saved_definition_before_runtime_branch_repair():
    snapshot = {
        "id": "wf_legacy_branch",
        "name": "Legacy branch",
        "nodes": [
            {"id": "start", "type": "start", "title": "开始", "config": {}},
            {
                "id": "condition",
                "type": "condition",
                "title": "判断",
                "config": {
                    "ifElseConfig": {
                        "_targetBranches": [{"id": "true"}],
                        "cases": [
                            {
                                "case_id": "true",
                                "conditions": [{"variable_selector": ["input"], "comparison_operator": "not empty"}],
                            }
                        ],
                    }
                },
            },
            {"id": "end", "type": "end", "title": "结束", "config": {}},
        ],
        # Legacy definitions may omit a branch sourceHandle. Execution repairs
        # this on a copy, but publication still identifies the saved version.
        "edges": [
            {"id": "e1", "source": "start", "target": "condition"},
            {"id": "e2", "source": "condition", "target": "end"},
        ],
        "settings": {},
    }

    result = await workflow_service.run_workflow(
        snapshot["id"],
        "hello",
        workspace_id="workspace-1",
        workflow_snapshot=snapshot,
    )

    assert result["status"] == "succeeded"
    assert result["workflowHash"] == workflow_service.workflow_definition_hash(snapshot)
    assert result["targetNodeId"] == ""
