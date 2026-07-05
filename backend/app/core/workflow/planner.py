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
    """构建执行计划，保证单节点执行和整流执行共用同一套校验。

    约定：
    - 未指定 target_node_id：整流执行，按主路径/分支规则构建完整计划。
    - 指定 target_node_id：单点执行，只执行当前节点本身，不自动补跑上游祖先节点。
    """

    _STATIC_REQUIRED_SOURCE_HANDLE_RULES: dict[str, set[str]] = {
        "loop": {"item", "done"},
        "iteration": {"item", "done"},
    }
    _NO_INCOMING_TYPES = {"start", "webhook"}
    _NO_OUTGOING_TYPES = {"end"}
    _ENTRY_TYPES = {"start", "webhook"}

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
        self._validate_ports_and_entry(nodes, edges, target_node_id)
        self._validate_connectivity(nodes, edges, target_node_id)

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

    def _validate_ports_and_entry(
        self,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        target_node_id: str | None,
    ):
        node_map = {node["id"]: node for node in nodes}
        incoming_count: dict[str, int] = {node["id"]: 0 for node in nodes}
        outgoing_count: dict[str, int] = {node["id"]: 0 for node in nodes}

        for edge in edges:
            source_id = edge["source"]
            target_id = edge["target"]
            source_node = node_map[source_id]
            target_node = node_map[target_id]
            source_type = str(source_node["type"])
            target_type = str(target_node["type"])
            incoming_count[target_id] += 1
            outgoing_count[source_id] += 1

            source_handle = edge.get("sourceHandle")
            allowed_source_handles = self._get_allowed_source_handles(source_node)
            if allowed_source_handles is not None:
                if not source_handle:
                    raise WorkflowValidationError(
                        f"连线 {edge['id']} 从 {source_node.get('title', source_id)} 出来时必须指定 sourceHandle。"
                    )
                if source_handle not in allowed_source_handles:
                    allowed = ", ".join(sorted(allowed_source_handles))
                    raise WorkflowValidationError(
                        f"连线 {edge['id']} 的 sourceHandle={source_handle} 不合法，节点 {source_node.get('title', source_id)} 只支持：{allowed}"
                    )

            if target_type in self._NO_INCOMING_TYPES:
                raise WorkflowValidationError(f"入口节点 {target_node.get('title', target_id)} 不能有上游连线。")
            if source_type in self._NO_OUTGOING_TYPES:
                raise WorkflowValidationError(f"结束节点 {source_node.get('title', source_id)} 不能有下游连线。")

        if target_node_id:
            return

        enabled_nodes = [node for node in nodes if node.get("enabled", True)]
        entry_nodes = [
            node
            for node in enabled_nodes
            if incoming_count[node["id"]] == 0 and node["type"] in self._ENTRY_TYPES
        ]
        if not entry_nodes:
            raise WorkflowValidationError("工作流必须包含至少一个没有上游连线的开始或 Webhook 入口节点。")

        terminal_nodes = [
            node
            for node in enabled_nodes
            if outgoing_count[node["id"]] == 0 and node["type"] == "end"
        ]
        if not terminal_nodes:
            raise WorkflowValidationError("工作流必须包含至少一个没有下游连线的结束节点。")

    def _collect_required_node_ids(
        self,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        target_node_id: str | None,
    ) -> set[str]:
        node_ids = {node["id"] for node in nodes}
        if not target_node_id:
            return node_ids

        # 单点执行语义：只运行当前选中的节点，而不是“执行到该节点”。
        # 上游依赖是否可用交给节点自己的输入解析和前端交互提示处理。
        return {target_node_id}

    def _validate_connectivity(
        self,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        target_node_id: str | None,
    ):
        if target_node_id:
            return

        enabled_nodes = [node for node in nodes if node.get("enabled", True)]
        incoming_edges = self._group_edges_by_target(edges)
        outgoing_edges = self._group_edges_by_source(edges)
        entry_node_ids = {
            node["id"]
            for node in enabled_nodes
            if node.get("type") in self._ENTRY_TYPES and not incoming_edges.get(node["id"])
        }
        end_node_ids = {
            node["id"]
            for node in enabled_nodes
            if node.get("type") == "end" and not outgoing_edges.get(node["id"])
        }

        reachable_from_entry = self._walk_graph(entry_node_ids, outgoing_edges, "target")
        unreachable_nodes = [
            node for node in enabled_nodes
            if node["id"] not in reachable_from_entry
        ]
        if unreachable_nodes:
            titles = "，".join(node.get("title", node["id"]) for node in unreachable_nodes[:5])
            raise WorkflowValidationError(
                f"存在开始节点无法到达的节点：{titles}。请检查这些节点是否已正确连接到工作流主路径。"
            )

        nodes_that_can_reach_end = self._walk_graph(end_node_ids, incoming_edges, "source")
        dead_end_nodes = [
            node for node in enabled_nodes
            if node.get("type") != "end" and node["id"] in reachable_from_entry and node["id"] not in nodes_that_can_reach_end
        ]
        if dead_end_nodes:
            titles = "，".join(node.get("title", node["id"]) for node in dead_end_nodes[:5])
            raise WorkflowValidationError(
                f"存在无法流向结束节点的节点：{titles}。请把这些节点继续连接到后续节点或结束节点。"
            )

        orphan_end_nodes = [
            node for node in enabled_nodes
            if node.get("type") == "end" and node["id"] not in reachable_from_entry
        ]
        if orphan_end_nodes:
            titles = "，".join(node.get("title", node["id"]) for node in orphan_end_nodes[:5])
            raise WorkflowValidationError(
                f"存在未接入主路径的结束节点：{titles}。请确保至少有一条执行路径能到达结束节点。"
            )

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

    def _get_allowed_source_handles(self, node: dict[str, Any]) -> set[str] | None:
        node_type = str(node.get("type") or "")
        if node_type == "condition":
            return self._get_condition_source_handles(node)
        return self._STATIC_REQUIRED_SOURCE_HANDLE_RULES.get(node_type)

    def _get_condition_source_handles(self, node: dict[str, Any]) -> set[str]:
        config = node.get("config") or {}
        if_else_config = config.get("ifElseConfig")
        if isinstance(if_else_config, dict):
            config = if_else_config
        elif isinstance(if_else_config, str) and if_else_config.strip():
            try:
                import json
                parsed = json.loads(if_else_config)
                if isinstance(parsed, dict):
                    config = parsed
            except Exception:
                config = {}

        handles: set[str] = set()
        cases = config.get("cases")
        if isinstance(cases, list):
            for item in cases:
                if isinstance(item, dict):
                    case_id = str(item.get("case_id") or "").strip()
                    if case_id:
                        handles.add(case_id)
        # 从 _targetBranches 获取分支 ID（优先，覆盖 cases）
        target_branches = config.get("_targetBranches")
        if isinstance(target_branches, list):
            for branch in target_branches:
                if isinstance(branch, dict):
                    branch_id = str(branch.get("id") or "").strip()
                    if branch_id:
                        handles.add(branch_id)
        # 兜底：如果没有从 _targetBranches 读到任何分支，至少加 false
        if not handles:
            handles.add("false")
        return handles

    def _walk_graph(
        self,
        start_node_ids: set[str],
        grouped_edges: dict[str, list[dict[str, Any]]],
        next_key: str,
    ) -> set[str]:
        visited = set(start_node_ids)
        stack = list(start_node_ids)
        while stack:
            current = stack.pop()
            for edge in grouped_edges.get(current, []):
                next_node_id = edge.get(next_key)
                if next_node_id and next_node_id not in visited:
                    visited.add(next_node_id)
                    stack.append(next_node_id)
        return visited
