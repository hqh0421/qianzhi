"""Workflow read-only tools for Agent/Copilot.

写操作已统一收归 edit_workflow 工具（edit_workflow.py）。
本文件仅保留只读查询工具。
"""

from __future__ import annotations

import copy
from typing import Any

from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.agent.node_catalog import build_exposed_node_catalog
from app.core.agent.node_catalog import get_node_schema as build_node_schema_by_type
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.nodes import create_default_node_registry
from app.core.nodes.catalog import list_node_definitions
from app.core.nodes.utils import start_variable_key
from app.core.workflow import GraphPlanner
from app.schemas.model import BaseSchema
from app.services import workflow_service

# ── Helpers ────────────────────────────────────────────────────


async def _load_workflow(
    session: AsyncSession | None, workflow_id: str, workspace_id: str | None
) -> dict[str, Any]:
    workflow = (
        await workflow_service.get_workflow_db(session, workflow_id, tenant_id=workspace_id)
        if session
        else workflow_service.get_workflow(workflow_id)
    )
    if not workflow:
        raise ValueError(f"工作流 {workflow_id} 不存在")
    return copy.deepcopy(workflow)


def _find_node(workflow: dict[str, Any], node_id: str) -> dict[str, Any]:
    for node in workflow.get("nodes", []):
        if node.get("id") == node_id:
            return node
    raise ValueError(f"节点 {node_id} 不存在")


def _node_catalog_map() -> dict[str, dict[str, Any]]:
    return {item["type"]: item for item in list_node_definitions()}


def _normalize_ref_name(value: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "_" for ch in value).strip("_")


def _node_reference_tags(node: dict[str, Any], catalog_map: dict[str, dict[str, Any]]) -> list[str]:
    node_id = str(node.get("id") or "")
    node_title = str(node.get("title") or node_id)
    node_type = str(node.get("type") or "")
    definition = catalog_map.get(node_type, {})
    outputs = definition.get("outputs") or []
    base_names = [
        candidate for candidate in {_normalize_ref_name(node_title), _normalize_ref_name(node_id)} if candidate
    ]
    tags: list[str] = []
    for output in outputs:
        port_id = str(output.get("id") or "output")
        for base_name in base_names:
            tags.append(f"{base_name}.{port_id}")
        if node_id:
            tags.append(f"{node_id}.{port_id}")
    seen: set[str] = set()
    result: list[str] = []
    for tag in tags:
        if tag and tag not in seen:
            seen.add(tag)
            result.append(tag)
    return result


def _workflow_variable_tags(workflow: dict[str, Any]) -> list[dict[str, str]]:
    variables: dict[str, dict[str, str]] = {}
    for node in workflow.get("nodes", []):
        if node.get("type") != "start":
            continue
        for item in node.get("config", {}).get("variables", []) or []:
            if not isinstance(item, dict):
                continue
            var_id = start_variable_key(item)
            label = str(item.get("label") or var_id).strip()
            if not var_id:
                continue
            variables[var_id] = {
                "id": var_id,
                "label": label or var_id,
                "type": str(item.get("type") or "paragraph"),
                "tag": var_id,
            }
    return list(variables.values())


# ── Input Schemas ──────────────────────────────────────────────


class ListNodesInput(BaseSchema):
    workflow_id: str
    workspace_id: str | None = Field(default=None, alias="workspaceId")


class GetWorkflowInput(BaseSchema):
    workflow_id: str
    workspace_id: str | None = Field(default=None, alias="workspaceId")


class ListWorkflowsInput(BaseSchema):
    workspace_id: str | None = Field(default=None, alias="workspaceId")


class SearchNodesInput(BaseSchema):
    workflow_id: str
    workspace_id: str | None = Field(default=None, alias="workspaceId")
    keyword: str
    node_type: str | None = None


class GetWorkflowRunOptionsInput(BaseSchema):
    workflow_id: str
    workspace_id: str | None = Field(default=None, alias="workspaceId")


class GetBlockTypeMetadataInput(BaseSchema):
    block_type: str = Field(description="节点类型，如 api、llm、code、condition 等")


class GetNodeUpstreamReferencesInput(BaseSchema):
    workflow_id: str
    workspace_id: str | None = Field(default=None, alias="workspaceId")
    node_ids: list[str] = Field(default_factory=list, alias="nodeIds")


class RunWorkflowInput(BaseSchema):
    workflow_id: str
    workspace_id: str | None = Field(default=None, alias="workspaceId")
    input_text: str = Field(default="", alias="inputText")
    target_node_id: str | None = Field(default=None, alias="targetNodeId")


class ListWorkflowRunsInput(BaseSchema):
    workflow_id: str
    workspace_id: str | None = Field(default=None, alias="workspaceId")
    limit: int = Field(default=10, ge=1, le=50)


class GetWorkflowRunTraceInput(BaseSchema):
    run_id: str = Field(alias="runId")
    workspace_id: str | None = Field(default=None, alias="workspaceId")


# ── Executors ──────────────────────────────────────────────────


async def _get_workflow(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"], payload.get("workspace_id"))
    nodes = workflow.get("nodes", [])
    edges = workflow.get("edges", [])
    node_types = {}
    for node in nodes:
        ntype = node.get("type", "unknown")
        node_types[ntype] = node_types.get(ntype, 0) + 1
    return AgentToolExecutionResult(
        ok=True,
        summary=f"已读取工作流 {workflow.get('name', workflow['id'])}",
        data={
            "workflow": {
                "id": workflow["id"],
                "name": workflow.get("name", ""),
                "description": workflow.get("description", ""),
                "nodeCount": len(nodes),
                "edgeCount": len(edges),
                "nodeTypes": node_types,
            },
            "nodes": nodes,
            "edges": edges,
        },
    )


async def _list_workflows(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workspace_id = str(payload.get("workspace_id") or "").strip()
    if session and not workspace_id:
        return AgentToolExecutionResult(
            ok=False,
            summary="Listing workflows requires workspace context",
            errors=["missing workspaceId"],
        )
    if session:
        workflows = await workflow_service.list_workflows_db(session, tenant_id=workspace_id)
    else:
        workflows = workflow_service.list_workflows()
    summaries = [
        {
            "id": workflow["id"],
            "name": workflow.get("name", ""),
            "description": workflow.get("description", ""),
            "nodeCount": len(workflow.get("nodes", [])),
            "edgeCount": len(workflow.get("edges", [])),
            "updatedAt": workflow.get("updatedAt", ""),
        }
        for workflow in workflows
    ]
    return AgentToolExecutionResult(
        ok=True,
        summary=f"Found {len(summaries)} workflow(s)",
        data={"workflows": summaries, "total": len(summaries)},
    )


async def _list_nodes(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"], payload.get("workspace_id"))
    return AgentToolExecutionResult(
        ok=True,
        summary=f"已读取工作流 {workflow.get('name', workflow['id'])} 的 {len(workflow.get('nodes', []))} 个节点",
        data={
            "workflow": {"id": workflow["id"], "name": workflow.get("name", "")},
            "nodes": workflow.get("nodes", []),
            "edges": workflow.get("edges", []),
        },
    )


async def _search_nodes(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"], payload.get("workspace_id"))
    keyword = payload["keyword"].lower()
    node_type = payload.get("node_type")
    matched = []
    for node in workflow.get("nodes", []):
        if node_type and node.get("type") != node_type:
            continue
        title = (node.get("title") or "").lower()
        node_id = (node.get("id") or "").lower()
        node_type_val = (node.get("type") or "").lower()
        if keyword in title or keyword in node_id or keyword in node_type_val:
            matched.append(node)
    return AgentToolExecutionResult(
        ok=True,
        summary=f"搜索到 {len(matched)} 个匹配节点",
        data={"keyword": payload["keyword"], "matchedNodes": matched, "totalNodes": len(workflow.get("nodes", []))},
    )


async def _get_block_type_metadata(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    block_type = payload["block_type"]
    registry = create_default_node_registry()
    definition = build_node_schema_by_type(block_type, registry)
    if not definition:
        available = [item.get("type") for item in build_exposed_node_catalog(registry)]
        return AgentToolExecutionResult(
            ok=False,
            summary=f"节点类型 {block_type} 不存在",
            errors=[
                f"可用类型: {', '.join(str(t) for t in available)}",
                "节点元数据已统一走 node schema 构建链路，请确认传入的是标准节点类型。",
            ],
        )
    return AgentToolExecutionResult(
        ok=True,
        summary=f"已获取节点类型 {block_type} 的元数据",
        data=definition,
    )


async def _get_workflow_run_options(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"], payload.get("workspace_id"))
    triggers: list[dict[str, Any]] = []
    for node in workflow.get("nodes", []):
        node_type = str(node.get("type") or "")
        if node_type not in {"start", "webhook"}:
            continue
        config = node.get("config", {}) or {}
        variables = []
        input_schema: dict[str, Any] = {"type": "object", "properties": {}, "required": []}
        if node_type == "start":
            for item in config.get("variables", []) or []:
                if not isinstance(item, dict):
                    continue
                field_id = start_variable_key(item)
                if not field_id:
                    continue
                field_type = str(item.get("type") or "paragraph")
                label = str(item.get("label") or field_id)
                required = bool(item.get("required"))
                variables.append({
                    "id": field_id,
                    "label": label,
                    "type": field_type,
                    "required": required,
                })
                input_schema["properties"][field_id] = {
                    "type": "string",
                    "title": label,
                    "description": f"{label}（{field_type}）",
                }
                if required:
                    input_schema["required"].append(field_id)
        elif node_type == "webhook":
            input_schema = {
                "type": "object",
                "properties": {"body": {"type": "object", "title": "Webhook 请求体"}},
                "required": [],
            }
        triggers.append({
            "nodeId": node["id"],
            "type": node_type,
            "title": node.get("title", node_type),
            "variables": variables,
            "inputSchema": input_schema,
        })
    return AgentToolExecutionResult(
        ok=True,
        summary=f"已读取 {len(triggers)} 个运行入口",
        data={"workflowId": workflow["id"], "triggers": triggers},
    )


async def _get_node_upstream_references(
    payload: dict[str, Any], session: AsyncSession | None
) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"], payload.get("workspace_id"))
    edges = workflow.get("edges", [])
    nodes = workflow.get("nodes", [])
    node_map = {str(node.get("id")): node for node in nodes}
    catalog_map = _node_catalog_map()
    variables = _workflow_variable_tags(workflow)
    planner = GraphPlanner(create_default_node_registry())
    results: list[dict[str, Any]] = []

    # 构建反向边映射：target → [edge]，用于向上游遍历
    incoming_edges: dict[str, list[dict[str, Any]]] = {}
    for edge in edges:
        target = edge.get("target")
        if target:
            incoming_edges.setdefault(target, []).append(edge)

    for node_id in payload.get("node_ids") or []:
        node = node_map.get(node_id)
        if not node:
            continue
        ancestor_ids = planner._walk_graph({node_id}, incoming_edges, "source")
        ancestor_ids.discard(node_id)
        accessible_blocks = []
        for ancestor_id in ancestor_ids:
            ancestor = node_map.get(ancestor_id)
            if not ancestor:
                continue
            accessible_blocks.append({
                "nodeId": ancestor_id,
                "title": ancestor.get("title", ""),
                "type": ancestor.get("type", ""),
                "outputs": _node_reference_tags(ancestor, catalog_map),
            })
        results.append({
            "nodeId": node_id,
            "title": node.get("title", ""),
            "type": node.get("type", ""),
            "accessibleNodes": accessible_blocks,
            "variables": variables,
        })

    return AgentToolExecutionResult(
        ok=True,
        summary=f"已读取 {len(results)} 个节点的上游引用信息",
        data={"workflowId": workflow["id"], "results": results},
    )


async def _run_workflow(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workspace_id = str(payload.get("workspace_id") or "").strip()
    if not workspace_id:
        return AgentToolExecutionResult(
            ok=False,
            summary="Running a workflow requires workspace context",
            errors=["missing workspaceId"],
        )
    if settings.workflow_execution_mode == "queued":
        input_text = str(payload.get("input_text") or "")
        if len(input_text) > 5000:
            return AgentToolExecutionResult(ok=False, summary="排队执行的输入不能超过 5000 个字符，未提交。")
        receipt = await workflow_service.enqueue_workflow_run(
            str(payload["workflow_id"]),
            input_text,
            workspace_id=workspace_id,
            target_node_id=payload.get("target_node_id"),
            invocation_source="workflow_tool",
            actor_user_id=payload.get("actor_user_id"),
        )
        # ok acknowledges submission only. Never synthesize an output or a completed run.
        return AgentToolExecutionResult(
            ok=True,
            summary=f"Workflow queued, not completed. Check list_workflow_runs for run {receipt['id']}.",
            data={
                "id": receipt["id"],
                "runId": receipt["id"],
                "workflowId": receipt["workflowId"],
                "status": "queued",
                "completed": False,
            },
        )
    result = await workflow_service.run_workflow(
        str(payload["workflow_id"]),
        str(payload.get("input_text") or ""),
        workspace_id=workspace_id,
        session=session,
        target_node_id=payload.get("target_node_id"),
        invocation_source="workflow_tool",
        actor_user_id=payload.get("actor_user_id"),
    )
    return AgentToolExecutionResult(
        ok=str(result.get("status") or "") not in {"failed", "error"},
        summary=f"Workflow run completed: {result.get('status', 'unknown')}",
        data=result,
    )


async def _list_workflow_runs(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    if session is None:
        return AgentToolExecutionResult(ok=False, summary="Workflow run history requires a database session")
    workspace_id = str(payload.get("workspace_id") or "").strip()
    if not workspace_id:
        return AgentToolExecutionResult(
            ok=False,
            summary="Workflow run history requires workspace context",
            errors=["missing workspaceId"],
        )
    runs = await workflow_service.list_workflow_runs_db(
        session,
        str(payload["workflow_id"]),
        limit=int(payload.get("limit") or 10),
        tenant_id=workspace_id,
    )
    return AgentToolExecutionResult(ok=True, summary=f"Found {len(runs)} workflow run(s)", data={"runs": runs})


async def _get_workflow_run_trace(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    if session is None:
        return AgentToolExecutionResult(ok=False, summary="Workflow run trace requires a database session")
    workspace_id = str(payload.get("workspace_id") or "").strip()
    if not workspace_id:
        return AgentToolExecutionResult(
            ok=False,
            summary="Workflow run trace requires workspace context",
            errors=["missing workspaceId"],
        )
    trace = await workflow_service.get_workflow_run_steps_db(
        session,
        str(payload["run_id"]),
        tenant_id=workspace_id,
    )
    if trace is None:
        return AgentToolExecutionResult(ok=False, summary="Workflow run not found")
    return AgentToolExecutionResult(ok=True, summary="Loaded workflow run trace", data=trace)


# ── Registration ───────────────────────────────────────────────


def register_workflow_tools(registry: AgentToolRegistry) -> None:
    registry.register(
        AgentToolDefinition(
            name="list_workflows",
            title="列出工作流",
            description="列出当前工作区的工作流，用于定位后续查询、编辑、运行或诊断的目标。",
            category="workflow",
            input_model=ListWorkflowsInput,
            executor=_list_workflows,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="list_nodes",
            title="查看节点",
            description="查看当前工作流的节点和连接。",
            category="workflow",
            input_model=ListNodesInput,
            executor=_list_nodes,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="run_workflow",
            title="运行工作流",
            description=(
                "仅当用户明确要求运行或测试时，使用测试输入执行工作流。"
                "queued 仅表示已排队，需查询运行记录确认结果。"
            ),
            category="workflow",
            input_model=RunWorkflowInput,
            executor=_run_workflow,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="list_workflow_runs",
            title="列出工作流运行记录",
            description="列出近期工作流运行记录，供故障诊断使用。",
            category="workflow",
            input_model=ListWorkflowRunsInput,
            executor=_list_workflow_runs,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="get_workflow_run_trace",
            title="读取工作流运行追踪",
            description="读取一次工作流运行的步骤级追踪、输入、输出和错误信息。",
            category="workflow",
            input_model=GetWorkflowRunTraceInput,
            executor=_get_workflow_run_trace,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="get_workflow",
            title="获取工作流详情",
            description="获取工作流的完整信息，包括节点类型统计。",
            category="workflow",
            input_model=GetWorkflowInput,
            executor=_get_workflow,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="search_nodes",
            title="搜索节点",
            description="按关键词搜索工作流中的节点，支持按类型过滤。",
            category="workflow",
            input_model=SearchNodesInput,
            executor=_search_nodes,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="get_block_type_metadata",
            title="获取节点类型元数据",
            description=(
                "查询指定节点类型的完整 schema，包括所有 subBlock 字段定义、输入输出端口等。"
                "用于了解某个节点类型支持哪些 config 字段。"
            ),
            category="workflow",
            input_model=GetBlockTypeMetadataInput,
            executor=_get_block_type_metadata,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="get_workflow_run_options",
            title="获取工作流运行入口",
            description="读取工作流可运行入口、每个入口的输入字段和必填项，供 Copilot 在修改或运行前确认触发方式。",
            category="workflow",
            input_model=GetWorkflowRunOptionsInput,
            executor=_get_workflow_run_options,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="get_node_upstream_references",
            title="获取节点上游引用",
            description="读取目标节点可引用的上游节点输出和开始节点变量，避免引用不存在的输入或输出。",
            category="workflow",
            input_model=GetNodeUpstreamReferencesInput,
            executor=_get_node_upstream_references,
        )
    )
