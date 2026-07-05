"""Workflow read-only tools for Agent/Copilot.

写操作已统一收归 edit_workflow 工具（edit_workflow.py）。
本文件仅保留只读查询工具。
"""

from __future__ import annotations

import copy
from typing import Any

from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.node_catalog import build_exposed_node_catalog, get_node_schema as build_node_schema_by_type
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.nodes import create_default_node_registry
from app.core.nodes.catalog import list_node_definitions
from app.core.workflow import GraphPlanner
from app.schemas.model import BaseSchema
from app.services import workflow_service


# ── Helpers ────────────────────────────────────────────────────


async def _load_workflow(session: AsyncSession | None, workflow_id: str) -> dict[str, Any]:
    workflow = await workflow_service.get_workflow_db(session, workflow_id) if session else workflow_service.get_workflow(workflow_id)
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
    base_names = [candidate for candidate in {_normalize_ref_name(node_title), _normalize_ref_name(node_id)} if candidate]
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
            var_id = str(item.get("id") or "").strip()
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


class GetWorkflowInput(BaseSchema):
    workflow_id: str


class SearchNodesInput(BaseSchema):
    workflow_id: str
    keyword: str
    node_type: str | None = None


class GetWorkflowRunOptionsInput(BaseSchema):
    workflow_id: str


class GetBlockTypeMetadataInput(BaseSchema):
    block_type: str = Field(description="节点类型，如 api、llm、code、condition 等")


class GetNodeUpstreamReferencesInput(BaseSchema):
    workflow_id: str
    node_ids: list[str] = Field(default_factory=list, alias="nodeIds")


class RenameWorkflowInput(BaseSchema):
    workflow_id: str = Field(description="要重命名的工作流 ID")
    name: str = Field(description="新的工作流名称，20 字以内", max_length=200)
    description: str = Field(description="工作流描述，概括输入、核心处理和输出，50 字以内", max_length=2000)


# ── Executors ──────────────────────────────────────────────────


async def _get_workflow(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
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


async def _list_nodes(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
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
    workflow = await _load_workflow(session, payload["workflow_id"])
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
    workflow = await _load_workflow(session, payload["workflow_id"])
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
                if not isinstance(item, dict) or not item.get("id"):
                    continue
                field_id = str(item["id"])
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
            input_schema = {"type": "object", "properties": {"body": {"type": "object", "title": "Webhook 请求体"}}, "required": []}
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


async def _get_node_upstream_references(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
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


async def _rename_workflow(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
    new_name = payload["name"].strip()
    if not new_name:
        return AgentToolExecutionResult(ok=False, summary="名称不能为空")
    if len(new_name) > 200:
        return AgentToolExecutionResult(ok=False, summary="名称不能超过 200 个字符")

    old_name = workflow.get("name", "")
    workflow["name"] = new_name
    workflow["description"] = payload.get("description", "")

    if session:
        await workflow_service.save_workflow_db(session, workflow)

    return AgentToolExecutionResult(
        ok=True,
        summary=f"已将工作流名称从「{old_name}」修改为「{new_name}」",
        data={
            "workflowId": workflow["id"],
            "name": new_name,
            "description": workflow.get("description", ""),
        },
    )


# ── Registration ───────────────────────────────────────────────


def register_workflow_tools(registry: AgentToolRegistry) -> None:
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
            description="查询指定节点类型的完整 schema，包括所有 subBlock 字段定义、输入输出端口等。用于了解某个节点类型支持哪些 config 字段。",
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
    registry.register(
        AgentToolDefinition(
            name="rename_workflow",
            title="重命名工作流",
            description="修改工作流的名称和描述。仅在首次生成工作流时调用一次，后续微调不应重复调用。",
            category="workflow",
            input_model=RenameWorkflowInput,
            executor=_rename_workflow,
        )
    )
