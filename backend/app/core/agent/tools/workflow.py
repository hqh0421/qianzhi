"""Workflow editing tools for Agent/Copilot."""

from __future__ import annotations

import copy
import hashlib
import time
import uuid
from typing import Any

from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.nodes import create_default_node_registry
from app.core.nodes.catalog import list_node_definitions
from app.core.workflow import GraphPlanner, WorkflowValidationError
from app.schemas.model import BaseSchema
from app.services import workflow_service


def _workflow_diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    before_nodes = {node["id"]: node for node in before.get("nodes", [])}
    after_nodes = {node["id"]: node for node in after.get("nodes", [])}
    before_edges = {edge["id"]: edge for edge in before.get("edges", [])}
    after_edges = {edge["id"]: edge for edge in after.get("edges", [])}
    return {
        "workflowId": after.get("id") or before.get("id"),
        "addedNodes": [node for node_id, node in after_nodes.items() if node_id not in before_nodes],
        "updatedNodes": [
            {"before": before_nodes[node_id], "after": node}
            for node_id, node in after_nodes.items()
            if node_id in before_nodes and before_nodes[node_id] != node
        ],
        "removedNodeIds": [node_id for node_id in before_nodes if node_id not in after_nodes],
        "addedEdges": [edge for edge_id, edge in after_edges.items() if edge_id not in before_edges],
        "updatedEdges": [
            {"before": before_edges[edge_id], "after": edge}
            for edge_id, edge in after_edges.items()
            if edge_id in before_edges and before_edges[edge_id] != edge
        ],
        "removedEdgeIds": [edge_id for edge_id in before_edges if edge_id not in after_edges],
    }


async def _load_workflow(session: AsyncSession | None, workflow_id: str) -> dict[str, Any]:
    workflow = await workflow_service.get_workflow_db(session, workflow_id) if session else workflow_service.get_workflow(workflow_id)
    if not workflow:
        raise ValueError(f"工作流 {workflow_id} 不存在")
    return copy.deepcopy(workflow)


async def _persist_workflow(session: AsyncSession | None, workflow: dict[str, Any]) -> dict[str, Any]:
    # 自动布局：每次保存前重排节点位置
    from app.core.workflow.autolayout import apply_autolayout_to_workflow
    workflow = apply_autolayout_to_workflow(workflow)
    if session:
        return await workflow_service.save_workflow_db(session, workflow)
    return workflow_service.save_workflow(workflow)


def _validate_node_type(node_type: str) -> dict[str, Any]:
    registry = create_default_node_registry()
    definition = registry.definition(node_type)
    if not definition or not definition.get("handlerAvailable"):
        raise ValueError(f"节点类型 {node_type} 当前不可用")
    return definition


def _node_id(workflow_id: str, node_type: str) -> str:
    ts = int(time.time() * 1000)
    nonce = uuid.uuid4().hex[:10]
    digest = hashlib.sha1(f"{workflow_id}:{node_type}:{ts}:{nonce}".encode("utf-8")).hexdigest()[:10]
    return f"{workflow_id}_{node_type}_{digest}"


def _edge_id(workflow_id: str, source_node_id: str, target_node_id: str, source_handle: str | None) -> str:
    payload = f"{workflow_id}:{source_node_id}:{target_node_id}:{source_handle or ''}"
    digest = hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]
    return f"e_{digest}"


def _find_node(workflow: dict[str, Any], node_id: str) -> dict[str, Any]:
    for node in workflow.get("nodes", []):
        if node.get("id") == node_id:
            return node
    raise ValueError(f"节点 {node_id} 不存在")


def _validate_workflow_definition(workflow: dict[str, Any]) -> None:
    registry = create_default_node_registry()
    planner = GraphPlanner(registry)
    planner.build_plan(workflow.get("nodes", []), workflow.get("edges", []))


class WorkflowToolBaseInput(BaseSchema):
    workflow_id: str
    dry_run: bool = Field(default=False, alias="dryRun")


class ListNodesInput(BaseSchema):
    workflow_id: str


class AddNodeInput(WorkflowToolBaseInput):
    node_type: str = Field(alias="nodeType")
    title: str
    description: str = ""
    config: dict[str, Any] = Field(default_factory=dict)
    position: dict[str, float] = Field(default_factory=dict)


class InsertNodeBeforeEndInput(AddNodeInput):
    end_node_id: str | None = Field(default=None, alias="endNodeId")


class UpdateNodeConfigInput(WorkflowToolBaseInput):
    node_id: str = Field(alias="nodeId")
    config: dict[str, Any] = Field(default_factory=dict)
    merge: bool = True


class RenameNodeInput(WorkflowToolBaseInput):
    node_id: str = Field(alias="nodeId")
    title: str


class DeleteNodeInput(WorkflowToolBaseInput):
    node_id: str = Field(alias="nodeId")


class ConnectNodesInput(WorkflowToolBaseInput):
    source_node_id: str = Field(alias="sourceNodeId")
    target_node_id: str = Field(alias="targetNodeId")
    source_handle: str | None = Field(default=None, alias="sourceHandle")
    target_handle: str | None = Field(default=None, alias="targetHandle")


class DisconnectNodesInput(WorkflowToolBaseInput):
    edge_id: str | None = Field(default=None, alias="edgeId")
    source_node_id: str | None = Field(default=None, alias="sourceNodeId")
    target_node_id: str | None = Field(default=None, alias="targetNodeId")


class GetWorkflowInput(BaseSchema):
    workflow_id: str


class SearchNodesInput(BaseSchema):
    workflow_id: str
    keyword: str
    node_type: str | None = None


class MoveNodeInput(WorkflowToolBaseInput):
    node_id: str = Field(alias="nodeId")
    position: dict[str, float]


class DuplicateNodeInput(WorkflowToolBaseInput):
    node_id: str = Field(alias="nodeId")
    title: str | None = None
    offset: dict[str, float] = Field(default_factory=lambda: {"x": 50, "y": 50})


class BatchUpdateConfigInput(WorkflowToolBaseInput):
    updates: list[dict[str, Any]]


class ValidateWorkflowInput(BaseSchema):
    workflow_id: str


class GetWorkflowRunOptionsInput(BaseSchema):
    workflow_id: str


class GetNodeUpstreamReferencesInput(BaseSchema):
    workflow_id: str
    node_ids: list[str] = Field(default_factory=list, alias="nodeIds")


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


async def _add_node(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
    before = copy.deepcopy(workflow)
    definition = _validate_node_type(payload["node_type"])
    node_id = _node_id(workflow["id"], payload["node_type"])
    position = payload.get("position") or {}
    node = {
        "id": node_id,
        "type": payload["node_type"],
        "title": payload["title"],
        "description": payload.get("description", ""),
        "config": payload.get("config", {}),
        "position": {"x": float(position.get("x", 120)), "y": float(position.get("y", 120))},
        "enabled": True,
        "outputs": {},
        "data": {"category": definition.get("category", "")},
    }
    workflow.setdefault("nodes", []).append(node)

    # 自动连线：找到 end 节点的前置节点，断开后改为 新节点→end
    nodes = workflow.get("nodes", [])
    edges = workflow.get("edges", [])
    wf_id = workflow["id"]
    end_node = next((n for n in nodes if n["type"] == "end"), None)
    if end_node and payload["node_type"] != "starter":
        # 找到所有指向 end 的边的 source + sourceHandle
        predecessor_edges = [
            (e["source"], e.get("sourceHandle"))
            for e in edges
            if e.get("target") == end_node["id"]
        ]
        # 移除旧的 predecessor→end 边
        workflow["edges"] = [
            e for e in edges
            if not (e.get("target") == end_node["id"] and e["source"] in [p[0] for p in predecessor_edges])
        ]
        # 添加 predecessor→新节点 和 新节点→end
        for pred, source_handle in predecessor_edges:
            new_edge: dict[str, Any] = {
                "id": _edge_id(wf_id, pred, node_id, source_handle),
                "source": pred,
                "target": node_id,
            }
            if source_handle:
                new_edge["sourceHandle"] = source_handle
            workflow["edges"].append(new_edge)
        workflow["edges"].append({
            "id": _edge_id(wf_id, node_id, end_node["id"], None),
            "source": node_id,
            "target": end_node["id"],
        })
    elif payload["node_type"] == "starter":
        # starter 节点：连接到 end（如果没有其他节点的话）
        if end_node and not any(e["source"] == node_id for e in workflow.get("edges", [])):
            workflow["edges"].append({
                "id": _edge_id(wf_id, node_id, end_node["id"], None),
                "source": node_id,
                "target": end_node["id"],
            })

    diff = _workflow_diff(before, workflow)
    if not payload.get("dry_run"):
        await _persist_workflow(session, workflow)
    return AgentToolExecutionResult(
        ok=True,
        summary=f"{'已预览' if payload.get('dry_run') else '已新增'}节点 {payload['title']}",
        data={"node": node, "workflowId": workflow["id"], "persisted": not payload.get("dry_run")},
        workflow_diff=diff,
    )


async def _insert_node_before_end(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
    before = copy.deepcopy(workflow)
    definition = _validate_node_type(payload["node_type"])
    node_id = _node_id(workflow["id"], payload["node_type"])
    position = payload.get("position") or {}
    node = {
        "id": node_id,
        "type": payload["node_type"],
        "title": payload["title"],
        "description": payload.get("description", ""),
        "config": payload.get("config", {}),
        "position": {"x": float(position.get("x", 120)), "y": float(position.get("y", 120))},
        "enabled": True,
        "outputs": {},
        "data": {"category": definition.get("category", "")},
    }
    workflow.setdefault("nodes", []).append(node)

    end_node = None
    if payload.get("end_node_id"):
        end_node = _find_node(workflow, payload["end_node_id"])
    else:
        end_node = next((item for item in workflow.get("nodes", []) if item.get("type") == "end"), None)

    if end_node:
        end_id = end_node["id"]
        incoming_edges = [edge for edge in workflow.get("edges", []) if edge.get("target") == end_id]
        workflow["edges"] = [edge for edge in workflow.get("edges", []) if edge.get("target") != end_id]
        if incoming_edges:
            for edge in incoming_edges:
                source_id = edge.get("source")
                if source_id:
                    workflow["edges"].append({
                        "id": _edge_id(workflow["id"], source_id, node_id, edge.get("sourceHandle")),
                        "source": source_id,
                        "target": node_id,
                    })
        workflow["edges"].append({
            "id": _edge_id(workflow["id"], node_id, end_id, None),
            "source": node_id,
            "target": end_id,
        })

    _validate_workflow_definition(workflow)
    diff = _workflow_diff(before, workflow)
    if not payload.get("dry_run"):
        await _persist_workflow(session, workflow)
    return AgentToolExecutionResult(
        ok=True,
        summary=f"{'已预览' if payload.get('dry_run') else '已插入'}节点 {payload['title']}",
        data={"node": node, "workflowId": workflow["id"], "persisted": not payload.get("dry_run")},
        workflow_diff=diff,
    )


async def _update_node_config(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
    before = copy.deepcopy(workflow)
    node = _find_node(workflow, payload["node_id"])
    incoming = payload.get("config", {})
    node["config"] = {**(node.get("config") or {}), **incoming} if payload.get("merge", True) else incoming
    diff = _workflow_diff(before, workflow)
    if not payload.get("dry_run"):
        await _persist_workflow(session, workflow)
    return AgentToolExecutionResult(
        ok=True,
        summary=f"{'已预览' if payload.get('dry_run') else '已更新'}节点 {node['title']} 配置",
        data={"node": node, "persisted": not payload.get("dry_run")},
        workflow_diff=diff,
    )


async def _rename_node(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
    before = copy.deepcopy(workflow)
    node = _find_node(workflow, payload["node_id"])
    old_title = node.get("title", "")
    node["title"] = payload["title"]
    diff = _workflow_diff(before, workflow)
    if not payload.get("dry_run"):
        await _persist_workflow(session, workflow)
    return AgentToolExecutionResult(
        ok=True,
        summary=f"{'已预览' if payload.get('dry_run') else '已重命名'}节点 {old_title} -> {payload['title']}",
        data={"node": node, "persisted": not payload.get("dry_run")},
        workflow_diff=diff,
    )


async def _delete_node(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
    before = copy.deepcopy(workflow)
    node = _find_node(workflow, payload["node_id"])
    node_id = node["id"]
    workflow["nodes"] = [item for item in workflow.get("nodes", []) if item.get("id") != node_id]
    workflow["edges"] = [
        edge
        for edge in workflow.get("edges", [])
        if edge.get("source") != node_id and edge.get("target") != node_id
    ]
    diff = _workflow_diff(before, workflow)
    if not payload.get("dry_run"):
        await _persist_workflow(session, workflow)
    return AgentToolExecutionResult(
        ok=True,
        summary=f"{'已预览' if payload.get('dry_run') else '已删除'}节点 {node.get('title', node_id)}",
        data={"nodeId": node_id, "persisted": not payload.get("dry_run")},
        workflow_diff=diff,
    )


async def _connect_nodes(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
    before = copy.deepcopy(workflow)
    _find_node(workflow, payload["source_node_id"])
    _find_node(workflow, payload["target_node_id"])

    for edge in workflow.get("edges", []):
        if (
            edge.get("source") == payload["source_node_id"]
            and edge.get("target") == payload["target_node_id"]
            and edge.get("sourceHandle") == payload.get("source_handle")
            and edge.get("targetHandle") == payload.get("target_handle")
        ):
            raise ValueError("这条连接已存在")

    edge = {
        "id": _edge_id(workflow["id"], payload["source_node_id"], payload["target_node_id"], payload.get("source_handle")),
        "source": payload["source_node_id"],
        "target": payload["target_node_id"],
    }
    if payload.get("source_handle"):
        edge["sourceHandle"] = payload["source_handle"]
    if payload.get("target_handle"):
        edge["targetHandle"] = payload["target_handle"]

    workflow.setdefault("edges", []).append(edge)
    _validate_workflow_definition(workflow)
    diff = _workflow_diff(before, workflow)
    if not payload.get("dry_run"):
        await _persist_workflow(session, workflow)
    return AgentToolExecutionResult(
        ok=True,
        summary=f"{'已预览' if payload.get('dry_run') else '已连接'}节点",
        data={"edge": edge, "persisted": not payload.get("dry_run")},
        workflow_diff=diff,
    )


async def _disconnect_nodes(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
    before = copy.deepcopy(workflow)
    edges = workflow.get("edges", [])
    edge_to_remove = None
    for edge in edges:
        if payload.get("edge_id") and edge.get("id") == payload["edge_id"]:
            edge_to_remove = edge
            break
        if (
            payload.get("source_node_id")
            and payload.get("target_node_id")
            and edge.get("source") == payload["source_node_id"]
            and edge.get("target") == payload["target_node_id"]
        ):
            edge_to_remove = edge
            break
    if not edge_to_remove:
        raise ValueError("没有找到需要删除的连接")

    workflow["edges"] = [edge for edge in edges if edge.get("id") != edge_to_remove.get("id")]
    diff = _workflow_diff(before, workflow)
    if not payload.get("dry_run"):
        await _persist_workflow(session, workflow)
    return AgentToolExecutionResult(
        ok=True,
        summary=f"{'已预览' if payload.get('dry_run') else '已删除'}连接 {edge_to_remove.get('id')}",
        data={"edgeId": edge_to_remove.get("id"), "persisted": not payload.get("dry_run")},
        workflow_diff=diff,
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


async def _move_node(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
    before = copy.deepcopy(workflow)
    node = _find_node(workflow, payload["node_id"])
    old_position = node.get("position", {})
    position = payload.get("position") or {}
    node["position"] = {"x": float(position.get("x", old_position.get("x", 0))), "y": float(position.get("y", old_position.get("y", 0)))}
    diff = _workflow_diff(before, workflow)
    if not payload.get("dry_run"):
        await _persist_workflow(session, workflow)
    return AgentToolExecutionResult(
        ok=True,
        summary=f"{'已预览' if payload.get('dry_run') else '已移动'}节点 {node.get('title', node['id'])}",
        data={"node": node, "persisted": not payload.get("dry_run")},
        workflow_diff=diff,
    )


async def _duplicate_node(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
    before = copy.deepcopy(workflow)
    source_node = _find_node(workflow, payload["node_id"])
    new_node_id = _node_id(workflow["id"], source_node.get("type", "unknown"))
    offset = payload.get("offset") or {"x": 50, "y": 50}
    source_position = source_node.get("position", {"x": 0, "y": 0})
    new_node = {
        "id": new_node_id,
        "type": source_node.get("type"),
        "title": payload.get("title") or f"{source_node.get('title', '')} 鍓湰",
        "description": source_node.get("description", ""),
        "config": copy.deepcopy(source_node.get("config", {})),
        "position": {
            "x": float(source_position.get("x", 0) + offset.get("x", 50)),
            "y": float(source_position.get("y", 0) + offset.get("y", 50)),
        },
        "enabled": True,
        "outputs": {},
        "data": copy.deepcopy(source_node.get("data", {})),
    }
    workflow.setdefault("nodes", []).append(new_node)
    diff = _workflow_diff(before, workflow)
    if not payload.get("dry_run"):
        await _persist_workflow(session, workflow)
    return AgentToolExecutionResult(
        ok=True,
        summary=f"{'已预览' if payload.get('dry_run') else '已复制'}节点 {source_node.get('title', source_node['id'])} -> {new_node['title']}",
        data={"sourceNode": source_node, "newNode": new_node, "persisted": not payload.get("dry_run")},
        workflow_diff=diff,
    )


async def _batch_update_config(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
    before = copy.deepcopy(workflow)
    updates = payload.get("updates") or []
    results = []
    for update in updates:
        node_id = update.get("nodeId")
        if not node_id:
            continue
        try:
            node = _find_node(workflow, node_id)
            incoming_config = update.get("config", {})
            merge = update.get("merge", True)
            node["config"] = {**(node.get("config") or {}), **incoming_config} if merge else incoming_config
            results.append({"nodeId": node_id, "success": True, "title": node.get("title", "")})
        except ValueError as e:
            results.append({"nodeId": node_id, "success": False, "error": str(e)})
    diff = _workflow_diff(before, workflow)
    if not payload.get("dry_run"):
        await _persist_workflow(session, workflow)
    return AgentToolExecutionResult(
        ok=True,
        summary=f"{'已预览' if payload.get('dry_run') else '已批量更新'} {len(results)} 个节点配置",
        data={"results": results, "persisted": not payload.get("dry_run")},
        workflow_diff=diff,
    )


async def _validate_workflow(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
    _validate_workflow_definition(workflow)
    return AgentToolExecutionResult(
        ok=True,
        summary=f"工作流 {workflow.get('name', workflow['id'])} 校验通过",
        data={
            "workflowId": workflow["id"],
            "nodeCount": len(workflow.get("nodes", [])),
            "edgeCount": len(workflow.get("edges", [])),
        },
    )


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
    # 去重并保持顺序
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
        if node.get("type") != "starter":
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


async def _get_workflow_run_options(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
    triggers: list[dict[str, Any]] = []
    for node in workflow.get("nodes", []):
        node_type = str(node.get("type") or "")
        if node_type not in {"starter", "webhook"}:
            continue
        config = node.get("config", {}) or {}
        variables = []
        input_schema = {"type": "object", "properties": {}, "required": []}
        if node_type == "starter":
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
        else:
            path = str(config.get("path") or "")
            method = str(config.get("method") or "POST").upper()
            variables = [{"id": "payload", "label": "Webhook Payload", "type": "json", "required": False}]
            input_schema = {
                "type": "object",
                "properties": {"payload": {"type": "object", "title": "Webhook Payload"}},
                "required": [],
            }
            triggers.append({
                "nodeId": node["id"],
                "nodeType": node_type,
                "title": node.get("title", ""),
                "isDefault": len(triggers) == 0,
                "method": method,
                "path": path,
                "variables": variables,
                "inputSchema": input_schema,
            })
            continue

        triggers.append({
            "nodeId": node["id"],
            "nodeType": node_type,
            "title": node.get("title", ""),
            "isDefault": len(triggers) == 0,
            "variables": variables,
            "inputSchema": input_schema,
        })

    return AgentToolExecutionResult(
        ok=True,
        summary=f"已读取工作流 {workflow.get('name', workflow['id'])} 的 {len(triggers)} 个运行入口",
        data={
            "workflowId": workflow["id"],
            "defaultTriggerNodeId": triggers[0]["nodeId"] if triggers else None,
            "triggers": triggers,
        },
    )


async def _get_node_upstream_references(payload: dict[str, Any], session: AsyncSession | None) -> AgentToolExecutionResult:
    workflow = await _load_workflow(session, payload["workflow_id"])
    edges = workflow.get("edges", [])
    nodes = workflow.get("nodes", [])
    node_map = {str(node.get("id")): node for node in nodes}
    catalog_map = _node_catalog_map()
    variables = _workflow_variable_tags(workflow)
    graph_edges = [{"source": edge.get("source"), "target": edge.get("target")} for edge in edges]
    planner = GraphPlanner(create_default_node_registry())
    results: list[dict[str, Any]] = []

    for node_id in payload.get("node_ids") or []:
        node = node_map.get(node_id)
        if not node:
            continue
        ancestor_ids = planner._walk_graph({edge["target"]: [edge["source"]] for edge in graph_edges}, node_id)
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
            name="add_node",
            title="新增节点",
            description="向工作流中新增一个节点，支持 dryRun 预览。",
            category="workflow",
            input_model=AddNodeInput,
            executor=_add_node,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="insert_node_before_end",
            title="插入结束前节点",
            description="新增一个节点，并自动插入到结束节点之前，适合 Copilot 增量添加流程步骤。",
            category="workflow",
            input_model=InsertNodeBeforeEndInput,
            executor=_insert_node_before_end,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="update_node_config",
            title="更新节点配置",
            description="更新指定节点的配置，支持 merge 和 dryRun。",
            category="workflow",
            input_model=UpdateNodeConfigInput,
            executor=_update_node_config,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="rename_node",
            title="重命名节点",
            description="修改节点标题，支持 dryRun。",
            category="workflow",
            input_model=RenameNodeInput,
            executor=_rename_node,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="delete_node",
            title="删除节点",
            description="删除节点及相关连线，支持 dryRun。",
            category="workflow",
            input_model=DeleteNodeInput,
            executor=_delete_node,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="connect_nodes",
            title="连接节点",
            description="连接两个节点，支持 dryRun 和分支 handle。",
            category="workflow",
            input_model=ConnectNodesInput,
            executor=_connect_nodes,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="disconnect_nodes",
            title="删除连接",
            description="删除一条连接，支持 dryRun。",
            category="workflow",
            input_model=DisconnectNodesInput,
            executor=_disconnect_nodes,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="validate_workflow",
            title="校验工作流",
            description="执行后端 DAG 校验，确认工作流是否可运行。",
            category="workflow",
            input_model=ValidateWorkflowInput,
            executor=_validate_workflow,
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
            name="move_node",
            title="移动节点",
            description="移动节点位置，支持 dryRun 预览。",
            category="workflow",
            input_model=MoveNodeInput,
            executor=_move_node,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="duplicate_node",
            title="复制节点",
            description="复制一个节点及其配置，支持 dryRun 预览。",
            category="workflow",
            input_model=DuplicateNodeInput,
            executor=_duplicate_node,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="batch_update_config",
            title="批量更新配置",
            description="批量更新多个节点的配置，支持 dryRun 预览。",
            category="workflow",
            input_model=BatchUpdateConfigInput,
            executor=_batch_update_config,
        )
    )
