"""Regression tests for the shared workflow node schema contract."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from app.core.agent.node_catalog import build_exposed_node_catalog
from app.core.agent.tools.edit_workflow.builders import _create_block_from_params
from app.core.agent.tools.edit_workflow.operations import _handle_edit
from app.core.agent.tools.edit_workflow.schemas import EditWorkflowOperation
from app.core.nodes import create_default_node_registry
from app.core.nodes.base import NodeExecutionContext
from app.core.nodes.catalog import FALLIBLE_NODE_TYPES, get_node_definition, list_node_definitions
from app.core.nodes.handlers._loop import IterationNodeHandler, LoopNodeHandler
from app.core.nodes.handlers._parallel import MergeNodeHandler
from app.core.nodes.utils import build_node_inputs
from app.core.workflow.lint import lint_workflow
from app.core.workflow.planner import GraphPlanner, WorkflowValidationError
from app.schemas.workflow import WorkflowNodeDefinitionSchema, WorkflowRunRequest
from app.services.workflow_service import _node_retry_count, run_workflow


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
    assert get_node_definition("schedule_trigger")["flow"]["acceptsIncoming"] is False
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
    schedule = catalog["schedule_trigger"]
    assert schedule["handlerAvailable"] is True
    assert {field["id"] for field in schedule["subBlocks"]} >= {
        "enabled", "scheduleType", "intervalMinutes", "timeOfDay", "weekdays", "timezone", "inputs",
    }

    search = catalog["search"]
    search_fields = {field["id"]: field for field in search["subBlocks"]}
    assert search_fields["fetchMode"]["defaultValue"] == "static"
    assert {option["value"] for option in search_fields["fetchMode"]["options"]} == {
        "search_only", "static", "enhanced",
    }
    assert search_fields["fetchMaxResults"]["condition"] == {
        "field": "fetchMode", "value": ["static", "enhanced"],
    }
    assert search_fields["dynamicMaxResults"]["condition"] == {
        "field": "fetchMode", "value": "enhanced",
    }
    assert {port["id"] for port in search["outputs"]} >= {
        "output", "results", "fetchedPages", "quality",
    }


def test_catalog_registry_and_api_schema_expose_the_same_node_types():
    registry = create_default_node_registry()
    definitions = list_node_definitions()
    catalog_types = {definition["type"] for definition in definitions}

    assert catalog_types == registry.supported_types()

    exposed = build_exposed_node_catalog(registry)
    serialized = [
        WorkflowNodeDefinitionSchema.model_validate(definition).model_dump(by_alias=True)
        for definition in exposed
    ]
    assert {definition["type"] for definition in serialized} == catalog_types
    assert all(definition["handlerAvailable"] is True for definition in serialized)
    assert all(definition["nodeCategory"] in {"blocks", "tools"} for definition in serialized)


def test_node_schema_api_preserves_mixed_options_defaults_and_helpers():
    registry = create_default_node_registry()
    exposed = {definition["type"]: definition for definition in build_exposed_node_catalog(registry)}
    datetime_schema = WorkflowNodeDefinitionSchema.model_validate(exposed["datetime"])
    datetime_fields = {field.id: field for field in datetime_schema.sub_blocks}
    format_field = datetime_fields["format"]

    assert isinstance(format_field.options[0], dict)
    assert format_field.default_value == "%Y-%m-%d %H:%M:%S"
    assert format_field.helper == "选择输出的日期时间格式。"

    classifier_schema = WorkflowNodeDefinitionSchema.model_validate(exposed["classifier"])
    classifier_fields = {field.id: field for field in classifier_schema.sub_blocks}
    assert classifier_fields["categories"].helper


def test_schedule_trigger_is_a_valid_workflow_entry():
    planner = GraphPlanner(create_default_node_registry())
    plan = planner.build_plan(
        [
            {"id": "schedule", "type": "schedule_trigger", "title": "Daily"},
            {"id": "end", "type": "end", "title": "End", "config": {"outputs": []}},
        ],
        [{"id": "edge", "source": "schedule", "target": "end"}],
    )
    assert [node["id"] for node in plan.nodes] == ["schedule", "end"]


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


def test_loop_container_repeats_body_until_output_matches_stop_condition():
    node = {
        "id": "loop",
        "type": "loop",
        "title": "Loop",
        "config": {
            "loop": {
                "initialValue": "pending",
                "maxIterations": 5,
                "stopWhen": {"operator": "equals", "value": "done"},
                "body": {
                    "entryNodeId": "value",
                    "nodes": [{
                        "id": "value",
                        "type": "variable",
                        "title": "Value",
                        "config": {"variableName": "result", "value": "done"},
                    }],
                    "edges": [],
                },
                "outputSelector": {"nodeId": "value", "output": "value"},
            }
        },
    }
    result = asyncio.run(LoopNodeHandler().execute(NodeExecutionContext(
        node=node, workflow={"nodes": [node], "edges": []}, user_input="",
        step_outputs={}, variables={}, workspace_id="workspace",
    )))

    assert result.status == "succeeded"
    assert result.outputs["iterations"] == 1
    assert result.outputs["result"] == "done"
    assert result.outputs["stoppedBy"] == "condition"


def test_loop_container_stops_at_max_iterations():
    node = {
        "id": "loop", "type": "loop", "title": "Loop",
        "config": {"loop": {
            "initialValue": "x", "maxIterations": 2,
            "stopWhen": {"operator": "equals", "value": "never"},
            "body": {"entryNodeId": "value", "nodes": [{
                "id": "value", "type": "variable", "title": "Value",
                "config": {"variableName": "result", "value": "x"},
            }], "edges": []},
            "outputSelector": {"nodeId": "value", "output": "value"},
        }},
    }
    result = asyncio.run(LoopNodeHandler().execute(NodeExecutionContext(
        node=node, workflow={"nodes": [node], "edges": []}, user_input="",
        step_outputs={}, variables={}, workspace_id="workspace",
    )))
    assert result.outputs["iterations"] == 2
    assert result.outputs["stoppedBy"] == "max_iterations"


def test_loop_container_contract_is_validated_by_planner():
    planner = GraphPlanner(create_default_node_registry())
    loop_node = {
        "id": "loop", "type": "loop", "title": "Loop",
        "config": {"loop": {
            "maxIterations": 101,
            "stopWhen": {"operator": "equals", "value": "done"},
            "body": {"entryNodeId": "value", "nodes": [{
                "id": "value", "type": "variable", "title": "Value", "config": {"value": "done"},
            }], "edges": []},
            "outputSelector": {"nodeId": "value", "output": "value"},
        }},
    }
    nodes = [
        {"id": "start", "type": "start", "title": "Start"},
        loop_node,
        {"id": "end", "type": "end", "title": "End", "config": {"outputs": []}},
    ]
    edges = [
        {"id": "e1", "source": "start", "target": "loop"},
        {"id": "e2", "source": "loop", "sourceHandle": "done", "target": "end"},
    ]
    with pytest.raises(WorkflowValidationError, match="maxIterations"):
        planner.build_plan(nodes, edges)

    loop_node["config"]["loop"]["maxIterations"] = 5
    planner.build_plan(nodes, edges)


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


# ── 错误分支与失败恢复（路线项 #4 第一部分）──


def test_catalog_marks_fallible_nodes_for_error_branching():
    fallible = get_node_definition("llm")
    assert fallible["fallible"] is True
    assert "error" not in [port["id"] for port in fallible["outputs"]]

    pure_logic = get_node_definition("condition")
    assert pure_logic["fallible"] is False
    assert get_node_definition("template")["fallible"] is False


def test_planner_accepts_error_source_handle_on_strict_branch_nodes():
    """condition/loop/iteration 的严格分支校验必须放行 error 出边。"""
    planner = GraphPlanner(create_default_node_registry())
    nodes = [
        {"id": "start", "type": "start", "title": "Start"},
        {
            "id": "cond",
            "type": "condition",
            "title": "Cond",
            "config": {
                "ifElseConfig": {
                    "_targetBranches": [{"id": "true"}, {"id": "false"}],
                    "cases": [{"case_id": "true", "conditions": []}],
                }
            },
        },
        {"id": "ok", "type": "end", "title": "OK", "config": {"outputs": []}},
        {"id": "err", "type": "end", "title": "Err", "config": {"outputs": []}},
    ]
    edges = [
        {"id": "e1", "source": "start", "target": "cond"},
        {"id": "e2", "source": "cond", "target": "ok", "sourceHandle": "true"},
        {"id": "e3", "source": "cond", "target": "err", "sourceHandle": "error"},
    ]
    plan = planner.build_plan(nodes, edges)
    assert {node["id"] for node in plan.nodes} == {"start", "cond", "ok", "err"}


@pytest.mark.asyncio
async def test_failed_node_without_error_branch_marks_run_failed_and_skips_downstream():
    """无 error 出边时失败节点终止分支，运行判为 failed。"""
    snapshot = {
        "id": "wf_no_error",
        "name": "NoErrorBranch",
        "nodes": [
            {"id": "start", "type": "start", "title": "开始", "config": {}, "enabled": True},
            {"id": "router", "type": "router", "title": "路由", "config": {"systemPrompt": "选分支"}, "enabled": True},
            {"id": "end", "type": "end", "title": "结束", "config": {"outputs": [{"variable": "r", "value": "{{start.output}}"}]}, "enabled": True},
        ],
        "edges": [
            {"id": "e1", "source": "start", "target": "router"},
            {"id": "e2", "source": "router", "target": "end"},
        ],
        "settings": {},
    }
    events: list[tuple[str, dict]] = []

    async def capture_event(event_type: str, payload: dict) -> None:
        events.append((event_type, payload))

    result = await run_workflow(
        snapshot["id"], "hello", workspace_id="workspace-1", workflow_snapshot=snapshot,
        event_callback=capture_event,
    )
    steps = {step["nodeId"]: step for step in result["steps"]}
    assert steps["router"]["status"] == "failed"
    # router 失败后成功出边不激活，end 被跳过
    assert steps["end"]["status"] == "skipped"
    assert result["status"] == "failed"
    assert result["errorBranchTaken"] == []
    assert result["unhandledFailures"] == ["router"]
    assert [(event_type, payload["nodeId"]) for event_type, payload in events] == [
        ("node_started", "start"),
        ("node_completed", "start"),
        ("node_started", "router"),
        ("node_failed", "router"),
        ("node_skipped", "end"),
    ]
    assert [step["executionOrder"] for step in result["steps"]] == [0, 1, 2]


@pytest.mark.asyncio
async def test_failed_node_with_error_branch_recovers_and_succeeds():
    """有 error 出边时失败被接住，错误分支运行，整次运行判为 succeeded。"""
    snapshot = {
        "id": "wf_with_error",
        "name": "WithErrorBranch",
        "nodes": [
            {"id": "start", "type": "start", "title": "开始", "config": {}, "enabled": True},
            {"id": "router", "type": "router", "title": "路由", "config": {"systemPrompt": "选分支"}, "enabled": True},
            {
                "id": "fallback",
                "type": "template",
                "title": "兜底",
                "config": {"template": "兜底结果"},
                "enabled": True,
            },
            # template 节点把渲染文本放在具名输出 `result` 上（与 LLM/router 一致：
            # 有结构化输出时 {{node.output}} 返回整体 JSON 信封，具名字段走 {{node.field}}）。
            {"id": "end", "type": "end", "title": "结束", "config": {"outputs": [{"variable": "r", "value": "{{fallback.result}}"}]}, "enabled": True},
        ],
        "edges": [
            {"id": "e1", "source": "start", "target": "router"},
            {"id": "e2", "source": "router", "target": "fallback", "sourceHandle": "error"},
            {"id": "e3", "source": "fallback", "target": "end"},
        ],
        "settings": {},
    }
    result = await run_workflow(
        snapshot["id"], "hello", workspace_id="workspace-1", workflow_snapshot=snapshot,
    )
    steps = {step["nodeId"]: step for step in result["steps"]}
    assert steps["router"]["status"] == "failed"
    assert steps["fallback"]["status"] == "succeeded"
    assert steps["end"]["status"] == "succeeded"
    assert result["status"] == "succeeded"
    assert result["errorBranchTaken"] == ["router"]
    assert result["unhandledFailures"] == []
    assert json.loads(result["output"]) == {"r": "兜底结果"}


def test_lint_reports_fallible_nodes_without_error_branch():
    workflow = {
        "nodes": [
            {"id": "start", "type": "start", "title": "Start"},
            {"id": "llm", "type": "llm", "title": "LLM"},
            {"id": "api", "type": "api", "title": "API", "config": {"url": "https://example.com"}},
            {"id": "tmpl", "type": "template", "title": "Tmpl"},
            {"id": "end", "type": "end", "title": "End", "config": {"outputs": []}},
        ],
        "edges": [
            {"id": "e1", "source": "start", "target": "llm"},
            {"id": "e2", "source": "llm", "target": "api"},
            {"id": "e3", "source": "api", "target": "tmpl", "sourceHandle": "error"},
            {"id": "e4", "source": "api", "target": "end"},
            {"id": "e5", "source": "tmpl", "target": "end"},
        ],
    }
    report = lint_workflow(workflow)
    missing = {item["blockId"] for item in report["nodesWithoutErrorBranch"]}
    assert "llm" in missing          # fallible, no error edge
    assert "api" not in missing       # fallible, has error edge
    assert "tmpl" not in missing      # not fallible
    # 诊断项不抬高 hasIssues（只有结构问题才抬高）
    assert report["hasIssues"] is False
    assert FALLIBLE_NODE_TYPES <= {"llm", "agent", "api", "tool", "code", "knowledge", "search",
                                   "table", "file", "file_parser", "classifier", "router",
                                   "evaluator", "translate", "iteration"}


# ── 动态分支：分类器/路由器端口与可达性诊断（路线项 #4 第二部分）──


def _branchy_planner():
    return GraphPlanner(create_default_node_registry())


def test_planner_validates_classifier_branch_handles():
    """分类器声明 categories 后，出边 sourceHandle 必须命中某个分类 id（或 error）。"""
    planner = _branchy_planner()
    nodes = [
        {"id": "start", "type": "start", "title": "Start"},
        {
            "id": "clf",
            "type": "classifier",
            "title": "意图",
            "config": {"categories": [
                {"id": "presale", "name": "售前"},
                {"id": "aftersale", "name": "售后"},
            ]},
        },
        {"id": "a", "type": "end", "title": "A", "config": {"outputs": []}},
        {"id": "b", "type": "end", "title": "B", "config": {"outputs": []}},
    ]
    # 合法：两个分类都有出边
    plan = planner.build_plan(nodes, [
        {"id": "e1", "source": "start", "target": "clf"},
        {"id": "e2", "source": "clf", "target": "a", "sourceHandle": "presale"},
        {"id": "e3", "source": "clf", "target": "b", "sourceHandle": "aftersale"},
    ])
    assert {n["id"] for n in plan.nodes} == {"start", "clf", "a", "b"}

    # 非法：sourceHandle 不在声明的分类里
    with pytest.raises(WorkflowValidationError):
        planner.build_plan(nodes, [
            {"id": "e1", "source": "start", "target": "clf"},
            {"id": "e2", "source": "clf", "target": "a", "sourceHandle": "nonexistent"},
        ])

    # error 出边始终放行
    planner.build_plan(nodes, [
        {"id": "e1", "source": "start", "target": "clf"},
        {"id": "e2", "source": "clf", "target": "a", "sourceHandle": "presale"},
        {"id": "e3", "source": "clf", "target": "b", "sourceHandle": "error"},
    ])


def test_classifier_without_categories_stays_passthrough():
    """未声明 categories 的分类器退化为非严格节点，允许默认出边（兼容存量直通连法）。"""
    planner = _branchy_planner()
    nodes = [
        {"id": "start", "type": "start", "title": "Start"},
        {"id": "clf", "type": "classifier", "title": "意图", "config": {}},
        {"id": "end", "type": "end", "title": "End", "config": {"outputs": []}},
    ]
    plan = planner.build_plan(nodes, [
        {"id": "e1", "source": "start", "target": "clf"},
        {"id": "e2", "source": "clf", "target": "end"},
    ])
    assert {n["id"] for n in plan.nodes} == {"start", "clf", "end"}


def test_planner_validates_router_branch_handles():
    """路由器声明 routes 后，出边 sourceHandle 必须为 router-{id}（或 error）。"""
    planner = _branchy_planner()
    nodes = [
        {"id": "start", "type": "start", "title": "Start"},
        {
            "id": "rt",
            "type": "router",
            "title": "路由",
            "config": {"routes": [{"id": "branch_a", "name": "A"}, {"id": "branch_b", "name": "B"}]},
        },
        {"id": "a", "type": "end", "title": "A", "config": {"outputs": []}},
        {"id": "b", "type": "end", "title": "B", "config": {"outputs": []}},
    ]
    plan = planner.build_plan(nodes, [
        {"id": "e1", "source": "start", "target": "rt"},
        {"id": "e2", "source": "rt", "target": "a", "sourceHandle": "router-branch_a"},
        {"id": "e3", "source": "rt", "target": "b", "sourceHandle": "router-branch_b"},
    ])
    assert {n["id"] for n in plan.nodes} == {"start", "rt", "a", "b"}

    with pytest.raises(WorkflowValidationError):
        planner.build_plan(nodes, [
            {"id": "e1", "source": "start", "target": "rt"},
            {"id": "e2", "source": "rt", "target": "a", "sourceHandle": "router-unknown"},
        ])


def test_router_without_routes_stays_passthrough():
    """未声明 routes 的路由器退化为非严格节点（error 分支测试依赖此兼容）。"""
    planner = _branchy_planner()
    nodes = [
        {"id": "start", "type": "start", "title": "Start"},
        {"id": "rt", "type": "router", "title": "路由", "config": {"systemPrompt": "x"}},
        {"id": "end", "type": "end", "title": "End", "config": {"outputs": []}},
    ]
    plan = planner.build_plan(nodes, [
        {"id": "e1", "source": "start", "target": "rt"},
        {"id": "e2", "source": "rt", "target": "end"},
    ])
    assert {n["id"] for n in plan.nodes} == {"start", "rt", "end"}


def test_router_handler_matches_route_id_to_selected_handle():
    """RouterNodeHandler 把模型回复匹配到 route id，并产出 router-{id} 句柄。"""
    from app.core.nodes.handlers._router import RouterNodeHandler

    handler = RouterNodeHandler()
    routes = [{"id": "branch_a", "name": "分支A"}, {"id": "branch_b", "name": "分支B"}]
    assert handler._match_route_id("branch_a", routes) == "branch_a"
    assert handler._match_route_id("我选 分支B", routes) == "branch_b"
    assert handler._match_route_id("branch_a", []) is None          # 无 routes 不匹配
    assert handler._match_route_id("totally unrelated", routes) is None

    parsed = handler._routes_from_config({"routes": json.dumps(routes)})
    assert [r["id"] for r in parsed] == ["branch_a", "branch_b"]
    assert handler._routes_from_config({"routes": "not-json"}) == []
    assert handler._routes_from_config({}) == []


def test_router_handler_builds_route_aware_system_prompt():
    from app.core.nodes.handlers._router import RouterNodeHandler

    handler = RouterNodeHandler()
    routes = [{"id": "branch_a", "name": "A", "description": "售前"}]
    prompt = handler._build_system_prompt("选择分支", routes)
    assert "branch_a" in prompt
    assert "只能从以下分支 ID 中选择一个" in prompt
    # 无 routes 时退化为原始提示
    assert handler._build_system_prompt("选择分支", []) == "选择分支"


@pytest.mark.asyncio
async def test_classifier_handler_emits_category_selected_handle():
    """分类器命中分类后，selected_handles 使用分类 id（无 id 时用 name）。"""
    from app.core.nodes.handlers._classifier import ClassifierNodeHandler

    handler = ClassifierNodeHandler()
    context = NodeExecutionContext(
        node={"id": "clf", "type": "classifier", "title": "意图", "config": {
            "categories": [
                {"id": "presale", "name": "售前", "keywords": ["产品", "价格", "购买"]},
                {"id": "aftersale", "name": "售后", "keywords": ["投诉", "退换"]},
            ],
        }},
        workflow={},
        user_input="我想买产品",
        step_outputs={},
        variables={},
        workspace_id="ws",
        inputs={},
    )
    result = await handler.execute(context)
    # 命中“售前”分类（keywords 含“产品”）
    assert result.status == "succeeded"
    assert "presale" in (result.selected_handles or set())


@pytest.mark.asyncio
async def test_classifier_uses_model_prompt_and_declared_category_ids(monkeypatch):
    captured = {}

    class Provider:
        async def chat_completion(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(text="aftersale")

    from app.core.model import openai_provider

    monkeypatch.setattr(openai_provider, "create_provider", lambda *_args, **_kwargs: Provider())
    from app.core.nodes.handlers._classifier import ClassifierNodeHandler

    categories = [
        {"id": "presale", "name": "售前", "description": "购买和价格"},
        {"id": "aftersale", "name": "售后", "description": "退款和维修"},
    ]
    model = SimpleNamespace(
        provider_id="openai", base_url="https://example.invalid", api_key="key", is_full_url=False,
        model="test-model",
    )
    result = await ClassifierNodeHandler().execute(NodeExecutionContext(
        node={"id": "clf", "type": "classifier", "title": "分类", "config": {
            "categories": categories, "prompt": "按业务含义分类", "temperature": 0.2,
        }},
        workflow={}, user_input="我要退款", step_outputs={}, variables={}, workspace_id="ws",
        model_config=model,
    ))

    assert result.selected_handles == {"aftersale"}
    assert result.outputs["selected"]["_source"] == "model"
    assert captured["model"] == "test-model"
    assert "按业务含义分类" in captured["messages"][0]["content"]
    assert "aftersale" in captured["messages"][0]["content"]


@pytest.mark.asyncio
async def test_parameter_extractor_uses_model_and_coerces_declared_types(monkeypatch):
    captured = {}

    class Provider:
        async def chat_completion(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(text='{"name":"张三","age":"28","vip":"true"}')

    from app.core.model import openai_provider

    monkeypatch.setattr(openai_provider, "create_provider", lambda *_args, **_kwargs: Provider())
    from app.core.nodes.handlers._variable import ParamExtractNodeHandler

    model = SimpleNamespace(
        provider_id="openai", base_url="https://example.invalid", api_key="key", is_full_url=False,
        model="test-model",
    )
    result = await ParamExtractNodeHandler().execute(NodeExecutionContext(
        node={"id": "extract", "type": "param-extract", "title": "提取", "config": {
            "text": "客户张三，28岁，VIP",
            "instruction": "提取客户资料",
            "parameters": [
                {"name": "name", "type": "string", "required": True},
                {"name": "age", "type": "integer", "required": True},
                {"name": "vip", "type": "boolean"},
            ],
        }},
        workflow={}, user_input="", step_outputs={}, variables={}, workspace_id="ws", model_config=model,
    ))

    assert result.status == "succeeded"
    assert result.outputs["params"] == {"name": "张三", "age": 28, "vip": True}
    assert captured["model"] == "test-model"
    assert "提取客户资料" in captured["messages"][0]["content"]


@pytest.mark.asyncio
async def test_parameter_extractor_falls_back_to_rules_without_model():
    from app.core.nodes.handlers._variable import ParamExtractNodeHandler

    result = await ParamExtractNodeHandler().execute(NodeExecutionContext(
        node={"id": "extract", "type": "param-extract", "title": "提取", "config": {
            "parameters": [{"name": "age", "type": "integer", "required": True}],
        }},
        workflow={}, user_input="age: 18", step_outputs={}, variables={}, workspace_id="ws",
    ))
    assert result.outputs["params"] == {"age": 18}


@pytest.mark.asyncio
async def test_json_and_list_nodes_use_declared_catalog_fields():
    from app.core.nodes.handlers._json import JsonNodeHandler
    from app.core.nodes.handlers._list import ListNodeHandler

    base = dict(workflow={}, user_input="", step_outputs={}, variables={}, workspace_id="ws")
    json_result = await JsonNodeHandler().execute(NodeExecutionContext(
        node={"id": "json", "type": "json", "title": "JSON", "config": {
            "operation": "get", "value": {"customer": {"name": "张三"}}, "path": "customer.name",
        }}, **base,
    ))
    list_result = await ListNodeHandler().execute(NodeExecutionContext(
        node={"id": "list", "type": "list", "title": "List", "config": {
            "operation": "slice", "items": [1, 2, 3, 4], "start": 1, "end": 3,
        }}, **base,
    ))
    assert json_result.outputs["result"] == "张三"
    assert list_result.outputs["result"] == [2, 3]


@pytest.mark.asyncio
async def test_variable_aggregator_selects_first_non_empty_or_collects_values():
    from app.core.nodes.handlers._variable import VarAggNodeHandler

    context = NodeExecutionContext(
        node={"id": "agg", "type": "var-agg", "title": "聚合", "config": {
            "variables": ["left.output", "right.output"], "mode": "first_non_empty",
        }}, workflow={}, user_input="", step_outputs={
            "left": '{"output":""}', "right": '{"output":"ok"}',
        }, variables={}, workspace_id="ws",
    )
    result = await VarAggNodeHandler().execute(context)
    assert result.outputs["result"] == "ok"
    context.node["config"]["mode"] = "collect"
    result = await VarAggNodeHandler().execute(context)
    assert result.outputs["result"] == ["", "ok"]


@pytest.mark.asyncio
async def test_template_node_supports_jinja_loops_conditions_and_filters():
    from app.core.nodes.handlers._template import TemplateNodeHandler

    result = await TemplateNodeHandler().execute(NodeExecutionContext(
        node={"id": "template", "type": "template", "title": "模板", "config": {
            "template": "{% for item in items %}{% if item.active %}{{ item.name | upper }}{% endif %}{% endfor %}",
        }},
        workflow={}, user_input="", step_outputs={},
        variables={"items": [{"name": "alpha", "active": True}, {"name": "beta", "active": False}]},
        workspace_id="ws",
    ))
    assert result.status == "succeeded"
    assert result.outputs == {"result": "ALPHA", "output": "ALPHA"}


@pytest.mark.asyncio
async def test_template_node_preserves_jinja_source_through_runtime_input_building():
    from app.core.nodes.handlers._template import TemplateNodeHandler

    node = {"id": "template", "type": "template", "title": "Template", "config": {
        "template": "{% for item in items %}{{ loop.index }}.{{ item.name }}{% if not loop.last %}, {% endif %}{% endfor %}",
    }}
    workflow = {"nodes": [node], "edges": []}
    inputs = build_node_inputs(
        node, workflow, "", {}, {"items": [{"name": "alpha"}, {"name": "beta"}]},
    )

    assert inputs["resolvedConfig"]["template"] == node["config"]["template"]
    result = await TemplateNodeHandler().execute(NodeExecutionContext(
        node=node, workflow=workflow, user_input="", step_outputs={},
        variables={"items": [{"name": "alpha"}, {"name": "beta"}]},
        workspace_id="ws", inputs=inputs,
    ))
    assert result.status == "succeeded"
    assert result.outputs["result"] == "1.alpha, 2.beta"


@pytest.mark.asyncio
async def test_template_node_reports_missing_variables_as_a_failed_step():
    from app.core.nodes.handlers._template import TemplateNodeHandler

    result = await TemplateNodeHandler().execute(NodeExecutionContext(
        node={"id": "template", "type": "template", "title": "Template", "config": {
            "template": "{{ missing_value }}",
        }},
        workflow={}, user_input="", step_outputs={}, variables={}, workspace_id="ws",
    ))
    assert result.status == "failed"
    assert result.error
    assert "missing_value" in result.error


def test_webhook_catalog_does_not_advertise_ignored_path_or_method_fields():
    definition = get_node_definition("webhook")
    assert definition["subBlocks"] == []
    assert "固定 POST 地址" in definition["description"]


def test_lint_reports_unconnected_branches():
    workflow = {
        "nodes": [
            {"id": "start", "type": "start", "title": "Start"},
            {
                "id": "clf",
                "type": "classifier",
                "title": "意图",
                "config": {"categories": [
                    {"id": "presale", "name": "售前"},
                    {"id": "aftersale", "name": "售后"},
                    {"id": "other", "name": "其他"},
                ]},
            },
            {
                "id": "rt",
                "type": "router",
                "title": "路由",
                "config": {"routes": [{"id": "branch_a", "name": "A"}]},
            },
            {"id": "end", "type": "end", "title": "End", "config": {"outputs": []}},
        ],
        "edges": [
            {"id": "e1", "source": "start", "target": "clf"},
            {"id": "e2", "source": "clf", "target": "end", "sourceHandle": "presale"},
            # aftersale / other 未连线
            {"id": "e3", "source": "start", "target": "rt"},
            # router-branch_a 未连线
            {"id": "e4", "source": "rt", "target": "end"},
        ],
    }
    report = lint_workflow(workflow)
    missing = {(item["blockId"], item["branch"]) for item in report["unconnectedBranches"]}
    assert ("clf", "aftersale") in missing
    assert ("clf", "other") in missing
    assert ("clf", "presale") not in missing
    assert ("rt", "router-branch_a") in missing
    # 诊断项不抬高 hasIssues
    assert report["hasIssues"] is False


def test_fallback_workflow_classifier_uses_branch_edges():
    """规则兜底的客服工作流必须用分类分支边，而非线性直连（否则会被 planner 拒绝）。"""
    from app.services.workflow_service import create_fallback_workflow

    workflow = create_fallback_workflow("客户自动回复")
    assert workflow["name"] == "客户自动回复工作流"
    clf_edges = [e for e in workflow["edges"] if e["source"] == "classifier"]
    assert clf_edges, "classifier should have outgoing edges"
    handles = {e.get("sourceHandle") for e in clf_edges}
    assert {"presale", "aftersale", "other"} <= handles
    # 兜底生成的完整工作流必须能通过 planner 校验
    planner = _branchy_planner()
    planner.build_plan(workflow["nodes"], workflow["edges"])


def test_copilot_edit_accepts_classifier_and_router_branch_handles():
    """Copilot edit_workflow 校验放行分类器/路由器的分支句柄，拒绝非法句柄。"""
    from app.core.agent.tools.edit_workflow.validation import validate_source_handle_for_block

    clf = {"type": "classifier", "config": {"categories": [{"id": "presale"}, {"id": "aftersale"}]}}
    assert validate_source_handle_for_block("presale", "classifier", clf)["valid"] is True
    assert validate_source_handle_for_block("error", "classifier", clf)["valid"] is True
    assert validate_source_handle_for_block("nope", "classifier", clf)["valid"] is False

    rt = {"type": "router", "config": {"routes": [{"id": "branch_a"}]}}
    assert validate_source_handle_for_block("router-branch_a", "router", rt)["valid"] is True
    assert validate_source_handle_for_block("router-unknown", "router", rt)["valid"] is False

    # 未声明分支时退化为直通，接受默认 source
    rt_empty = {"type": "router", "config": {}}
    assert validate_source_handle_for_block("source", "router", rt_empty)["valid"] is True
