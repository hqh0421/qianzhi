"""Regression tests for the shared workflow node schema contract."""

import asyncio

import pytest

from app.core.agent.node_catalog import build_exposed_node_catalog
from app.core.agent.tools.edit_workflow.builders import _create_block_from_params
from app.core.agent.tools.edit_workflow.operations import _handle_edit
from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation
from app.core.nodes import create_default_node_registry
from app.core.nodes.base import NodeExecutionContext
from app.core.nodes.handlers._loop import IterationNodeHandler
from app.core.nodes.handlers._parallel import MergeNodeHandler
from app.core.nodes.catalog import get_node_definition, list_node_definitions
from app.core.nodes.utils import build_node_inputs
from app.core.workflow.planner import GraphPlanner, WorkflowValidationError
from app.schemas.workflow import WorkflowRunRequest
from app.services.workflow_service import _node_retry_count


def test_catalog_defines_flow_independently_of_data_and_runtime_inputs():
    definitions = list_node_definitions()
    assert definitions

    for definition in definitions:
        flow = definition["flow"]
        assert flow["targetHandle"] == "input"
        assert isinstance(flow["acceptsIncoming"], bool)
        assert isinstance(flow["emitsOutgoing"], bool)
        assert isinstance(definition["runtimeInputs"], list)
        assert all(port.get("valueType") for port in definition["inputs"] + definition["outputs"])

    assert get_node_definition("start")["flow"]["acceptsIncoming"] is False
    assert get_node_definition("webhook")["flow"]["acceptsIncoming"] is False
    assert get_node_definition("end")["flow"]["emitsOutgoing"] is False


def test_agent_catalog_exposes_the_same_flow_and_runtime_contract():
    catalog = {
        item["type"]: item
        for item in build_exposed_node_catalog(create_default_node_registry())
    }

    datetime_definition = catalog["datetime"]
    assert datetime_definition["flow"]["acceptsIncoming"] is True
    assert datetime_definition["runtimeInputs"] == []
    assert datetime_definition["handlerAvailable"] is True
    assert catalog["llm"]["runtimeInputs"] == catalog["llm"]["inputs"]
    assert any(port["id"] == "items" and port["valueType"] == "array" for port in catalog["iteration"]["outputs"])
    assert any(field["id"] == "iteration" for field in catalog["iteration"]["subBlocks"])


def test_explicit_data_binding_does_not_depend_on_edge_target_handle():
    node = {
        "id": "request",
        "type": "api",
        "title": "request",
        "config": {"body": {"customer": {}}},
        "dataBindings": [
            {
                "sourceNodeId": "lookup",
                "sourceOutput": "email",
                "targetField": "body.customer.email",
            }
        ],
    }
    inputs = build_node_inputs(
        node=node,
        workflow={"edges": [{"source": "lookup", "target": "request", "targetHandle": "input"}]},
        user_input="",
        step_outputs={"lookup": '{"email":"person@example.com"}'},
        variables={},
    )

    assert inputs["resolvedConfig"]["body"]["customer"]["email"] == "person@example.com"
    assert inputs["dataBindings"] == {"body.customer.email": "person@example.com"}
    assert inputs["bindingErrors"] == []


def test_full_workflow_validates_data_binding_source_and_declared_output():
    planner = GraphPlanner(create_default_node_registry())
    nodes = [
        {"id": "start", "type": "start", "title": "Start"},
        {"id": "clock", "type": "datetime", "title": "Clock"},
        {
            "id": "request",
            "type": "api",
            "title": "Request",
            "dataBindings": [{
                "sourceNodeId": "clock",
                "sourceOutput": "datetime",
                "targetField": "body.sentAt",
            }],
        },
        {"id": "end", "type": "end", "title": "End"},
    ]
    edges = [
        {"id": "e1", "source": "start", "target": "clock"},
        {"id": "e2", "source": "clock", "target": "request"},
        {"id": "e3", "source": "request", "target": "end"},
    ]

    planner.build_plan(nodes, edges)

    nodes[2]["dataBindings"][0]["sourceOutput"] = "notDeclared"
    with pytest.raises(WorkflowValidationError, match="未声明的输出字段"):
        planner.build_plan(nodes, edges)

    nodes[2]["dataBindings"][0]["sourceOutput"] = "datetime"
    nodes[2]["dataBindings"][0]["sourceNodeId"] = "end"
    with pytest.raises(WorkflowValidationError, match="上游执行路径"):
        planner.build_plan(nodes, edges)

    nodes[2]["dataBindings"][0]["sourceNodeId"] = "clock"
    nodes[2]["dataBindings"][0]["targetField"] = "timeout"
    with pytest.raises(WorkflowValidationError, match="类型 .* 不兼容"):
        planner.build_plan(nodes, edges)


def test_single_node_execution_keeps_data_binding_validation_isolated():
    planner = GraphPlanner(create_default_node_registry())
    plan = planner.build_plan(
        [{
            "id": "clock",
            "type": "datetime",
            "title": "Clock",
            "dataBindings": "intentionally ignored for an isolated node test",
        }],
        [],
        target_node_id="clock",
    )

    assert [node["id"] for node in plan.nodes] == ["clock"]


def test_retries_require_explicit_opt_in_for_non_idempotent_operations():
    assert _node_retry_count({"type": "api", "config": {"method": "GET", "retries": 2}}) == 2
    assert _node_retry_count({"type": "api", "config": {"method": "POST", "retries": 2}}) == 0
    assert _node_retry_count({
        "type": "api",
        "config": {"method": "POST", "retries": 2, "retryNonIdempotent": True},
    }) == 2
    assert _node_retry_count({"type": "tool", "config": {"retries": 2}}) == 0


def test_copilot_edit_protocol_preserves_and_validates_data_bindings():
    validation_errors: list[dict] = []
    node = _create_block_from_params(
        "request",
        {
            "type": "api",
            "name": "Request",
            "dataBindings": [{
                "sourceNodeId": "clock",
                "sourceOutput": "datetime",
                "targetField": "body.sentAt",
            }],
        },
        skipped=[],
        validation_errors=validation_errors,
    )
    assert node["dataBindings"] == [{
        "sourceNodeId": "clock",
        "sourceOutput": "datetime",
        "targetField": "body.sentAt",
    }]
    assert validation_errors == []

    workflow = {"nodes": [node], "edges": []}
    context = {"skipped_items": [], "validation_errors": [], "deferred_connections": []}
    _handle_edit(
        workflow,
        EditWorkflowOperation(
            operation_type="edit",
            block_id="request",
            params={"dataBindings": [{"sourceNodeId": "clock", "targetField": "query.at"}]},
        ),
        context,
    )
    assert workflow["nodes"][0]["dataBindings"] == [{
        "sourceNodeId": "clock",
        "sourceOutput": "output",
        "targetField": "query.at",
    }]


def test_node_run_request_accepts_ephemeral_pinned_outputs():
    request = WorkflowRunRequest.model_validate({
        "workflowId": "wf_demo",
        "nodeId": "request",
        "pinnedStepOutputs": {"clock": '{"datetime":"2026-08-07"}'},
    })
    assert request.pinned_step_outputs == {"clock": '{"datetime":"2026-08-07"}'}


def test_iteration_container_requires_a_valid_acyclic_body_graph():
    planner = GraphPlanner(create_default_node_registry())
    nodes = [
        {"id": "start", "type": "start", "title": "Start"},
        {
            "id": "iterate",
            "type": "iteration",
            "title": "Iterate",
            "config": {
                "iteration": {
                    "inputSelector": "{{start.items}}",
                    "parallelism": 2,
                    "errorStrategy": "continue_on_error",
                    "body": {
                        "entryNodeId": "format",
                        "nodes": [{"id": "format", "type": "template", "title": "Format"}],
                        "edges": [],
                    },
                    "outputSelector": {"nodeId": "format", "output": "output"},
                }
            },
        },
        {"id": "end", "type": "end", "title": "End"},
    ]
    edges = [
        {"id": "e1", "source": "start", "target": "iterate"},
        {"id": "e2", "source": "iterate", "sourceHandle": "output", "target": "end"},
    ]

    planner.build_plan(nodes, edges)

    nodes[1]["config"]["iteration"]["body"]["edges"] = [
        {"source": "format", "target": "format"},
    ]
    with pytest.raises(WorkflowValidationError, match="self-connect"):
        planner.build_plan(nodes, edges)


def test_iteration_container_executes_body_per_item_and_aggregates_in_order():
    node = {
        "id": "iterate",
        "type": "iteration",
        "title": "Iterate",
        "config": {
            "iteration": {
                "inputSelector": ["one", "two"],
                "parallelism": 2,
                "errorStrategy": "fail_fast",
                "body": {
                    "entryNodeId": "format",
                    "nodes": [{
                        "id": "format",
                        "type": "template",
                        "title": "Format",
                        "config": {"template": "item={{iteration.item}}/{{iteration.index}}"},
                    }],
                    "edges": [],
                },
                "outputSelector": {"nodeId": "format", "output": "output"},
            }
        },
    }
    result = asyncio.run(IterationNodeHandler().execute(NodeExecutionContext(
        node=node,
        workflow={"nodes": [node], "edges": []},
        user_input="",
        step_outputs={},
        variables={},
        workspace_id="workspace",
    )))

    assert result.status == "succeeded"
    assert result.selected_handles == {"output"}
    assert result.outputs["items"] == ["item=one/0", "item=two/1"]
    assert result.outputs["succeeded"] == 2


def test_merge_node_collects_direct_branch_outputs():
    node = {"id": "merge", "type": "merge", "title": "Merge"}
    result = asyncio.run(MergeNodeHandler().execute(NodeExecutionContext(
        node=node,
        workflow={"edges": [{"source": "left", "target": "merge"}, {"source": "right", "target": "merge"}]},
        user_input="", step_outputs={"left": '{"value":1}', "right": "ok"}, variables={}, workspace_id="workspace",
    )))
    assert result.outputs["count"] == 2
    assert result.outputs["items"]["left"] == {"value": 1}
    assert result.outputs["items"]["right"] == "ok"
