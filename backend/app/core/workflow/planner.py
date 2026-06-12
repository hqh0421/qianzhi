"""工作流执行计划与 DAG 校验。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.nodes.registry import NodeRegistry


class WorkflowValidationError(ValueError):
    """工作流定义不可执行。"""


@dataclass
class ExecutionPlan:
    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]]
    incoming_edges: dict[str, list[dict[str, Any]]]
    outgoing_edges: dict[str, list[dict[str, Any]]]


class GraphPlanner:
    """构建执行计划，保证单节点执行和整流执行共用同一套校验。"""

    def __init__(self, registry: NodeRegistry):
        self.registry = registry

    def build_plan(
        self,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        target_node_id: str | None = None,
    ) -> ExecutionPlan:
        self._validate_nodes(nodes, target_node_id)
        self._validate_edges(nodes, edges)

        required_node_ids = self._collect_required_node_ids(nodes, edges, target_node_id)
        plan_nodes = [node for node in nodes if node["id"] in required_node_ids]
        plan_edges = [
            edge
            for edge in edges
            if edge.get("source") in required_node_ids and edge.get("target") in required_node_ids
        ]
        ordered_nodes = self._topological_sort(plan_nodes, plan_edges)
        return ExecutionPlan(
            nodes=ordered_nodes,
            edges=plan_edges,
            incoming_edges=self._group_edges_by_target(plan_edges),
            outgoing_edges=self._group_edges_by_source(plan_edges),
        )

    def _validate_nodes(self, nodes: list[dict[str, Any]], target_node_id: str | None):
        if not nodes:
            raise WorkflowValidationError("工作流没有节点，无法执行。")

        node_ids: set[str] = set()
        for node in nodes:
            node_id = node.get("id")
            node_type = node.get("type")
            if not node_id:
                raise WorkflowValidationError("存在缺少 id 的节点。")
            if node_id in node_ids:
                raise WorkflowValidationError(f"节点 id 重复：{node_id}")
            node_ids.add(node_id)
            if not node_type:
                raise WorkflowValidationError(f"节点 {node_id} 缺少 type。")
            if not self.registry.has(str(node_type)):
                supported = ", ".join(sorted(self.registry.supported_types()))
                raise WorkflowValidationError(f"节点 {node.get('title', node_id)} 的类型 {node_type} 暂无后端执行器。支持类型：{supported}")

        if target_node_id and target_node_id not in node_ids:
            raise WorkflowValidationError(f"目标节点 {target_node_id} 不存在。")

    def _validate_edges(self, nodes: list[dict[str, Any]], edges: list[dict[str, Any]]):
        node_ids = {node["id"] for node in nodes}
        edge_ids: set[str] = set()
        for edge in edges:
            edge_id = edge.get("id")
            source = edge.get("source")
            target = edge.get("target")
            if not edge_id:
                raise WorkflowValidationError("存在缺少 id 的连线。")
            if edge_id in edge_ids:
                raise WorkflowValidationError(f"连线 id 重复：{edge_id}")
            edge_ids.add(edge_id)
            if source not in node_ids:
                raise WorkflowValidationError(f"连线 {edge_id} 的源节点不存在：{source}")
            if target not in node_ids:
                raise WorkflowValidationError(f"连线 {edge_id} 的目标节点不存在：{target}")
            if source == target:
                raise WorkflowValidationError(f"连线 {edge_id} 不能连接节点自身。")

    def _collect_required_node_ids(
        self,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        target_node_id: str | None,
    ) -> set[str]:
        node_ids = {node["id"] for node in nodes}
        if not target_node_id:
            return node_ids

        required = {target_node_id}
        reverse_edges: dict[str, list[str]] = {}
        for edge in edges:
            reverse_edges.setdefault(edge["target"], []).append(edge["source"])

        stack = [target_node_id]
        while stack:
            current = stack.pop()
            for parent in reverse_edges.get(current, []):
                if parent not in required:
                    required.add(parent)
                    stack.append(parent)
        return required

    def _topological_sort(self, nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> list[dict[str, Any]]:
        node_map = {node["id"]: node for node in nodes}
        in_degree: dict[str, int] = {node["id"]: 0 for node in nodes}
        children: dict[str, list[str]] = {node["id"]: [] for node in nodes}

        for edge in edges:
            source = edge.get("source")
            target = edge.get("target")
            if source in in_degree and target in in_degree:
                in_degree[target] += 1
                children[source].append(target)

        queue = [node_id for node_id, degree in in_degree.items() if degree == 0]
        result: list[dict[str, Any]] = []
        while queue:
            node_id = queue.pop(0)
            result.append(node_map[node_id])
            for child in children[node_id]:
                in_degree[child] -= 1
                if in_degree[child] == 0:
                    queue.append(child)

        if len(result) != len(nodes):
            cyclic_ids = [node_id for node_id, degree in in_degree.items() if degree > 0]
            raise WorkflowValidationError(f"工作流存在环路，无法执行。涉及节点：{', '.join(cyclic_ids)}")

        return result

    def _group_edges_by_target(self, edges: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
        grouped: dict[str, list[dict[str, Any]]] = {}
        for edge in edges:
            grouped.setdefault(edge["target"], []).append(edge)
        return grouped

    def _group_edges_by_source(self, edges: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
        grouped: dict[str, list[dict[str, Any]]] = {}
        for edge in edges:
            grouped.setdefault(edge["source"], []).append(edge)
        return grouped
