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
        # Iteration is a container whose outer graph only continues after the
        # body has aggregated its ordered output array. It is not the legacy
        # loop fan-out node.
        "iteration": {"output"},
    }
    _NO_INCOMING_TYPES = {"start", "webhook", "schedule_trigger"}
    _NO_OUTGOING_TYPES = {"end"}
    _ENTRY_TYPES = {"start", "webhook", "schedule_trigger"}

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
        self._validate_data_bindings(nodes, edges, target_node_id)
        self._validate_iteration_subgraphs(nodes, target_node_id)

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
            raise WorkflowValidationError("工作流必须包含至少一个没有上游连线的开始、Webhook 或定时触发入口节点。")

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

    def _validate_data_bindings(
        self,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        target_node_id: str | None,
    ) -> None:
        """Validate explicit data mappings for persisted/full workflow execution.

        A mapping is data flow, not a control-flow handle.  It must nevertheless
        originate from an ancestor that has run before the target node.  Single
        node runs deliberately skip this check: they are isolated node tests and
        may inject values without a complete upstream graph.
        """
        if target_node_id:
            return

        node_map = {str(node["id"]): node for node in nodes}
        incoming_edges = self._group_edges_by_target(edges)
        ancestor_cache: dict[str, set[str]] = {}

        def ancestors(node_id: str) -> set[str]:
            cached = ancestor_cache.get(node_id)
            if cached is not None:
                return cached
            result: set[str] = set()
            for edge in incoming_edges.get(node_id, []):
                source_id = str(edge.get("source") or "")
                if source_id and source_id not in result:
                    result.add(source_id)
                    result.update(ancestors(source_id))
            ancestor_cache[node_id] = result
            return result

        for node in nodes:
            node_id = str(node["id"])
            bindings = node.get("dataBindings")
            if bindings is None:
                continue
            if not isinstance(bindings, list):
                raise WorkflowValidationError(f"节点 {node.get('title', node_id)} 的 dataBindings 必须是数组。")

            available_ancestors = ancestors(node_id)
            for index, binding in enumerate(bindings):
                prefix = f"节点 {node.get('title', node_id)} 的 dataBindings[{index}]"
                if not isinstance(binding, dict):
                    raise WorkflowValidationError(f"{prefix} 必须是对象。")
                source_id = str(binding.get("sourceNodeId") or "").strip()
                source_output = str(binding.get("sourceOutput") or "output").strip()
                target_field = str(binding.get("targetField") or "").strip()
                if not source_id or not target_field:
                    raise WorkflowValidationError(f"{prefix} 必须包含 sourceNodeId 和 targetField。")
                if source_id not in node_map:
                    raise WorkflowValidationError(f"{prefix} 引用了不存在的来源节点 {source_id}。")
                if source_id not in available_ancestors:
                    raise WorkflowValidationError(f"{prefix} 的来源节点必须位于当前节点的上游执行路径。")
                if node_map[source_id].get("enabled", True) is False:
                    raise WorkflowValidationError(f"{prefix} 引用了已禁用的来源节点。")

                # "output" is the cross-node default envelope. Named fields must
                # be explicitly advertised by the source node's canonical schema.
                if source_output not in {"", "output"}:
                    source_type = str(node_map[source_id].get("type") or "")
                    definition = self.registry.definition(source_type) or {}
                    outputs_by_id = {
                        str(port.get("id") or ""): port
                        for port in (definition.get("outputs") or [])
                        if isinstance(port, dict)
                    }
                    if source_output not in outputs_by_id:
                        raise WorkflowValidationError(
                            f"{prefix} 引用了来源节点未声明的输出字段 {source_output}。"
                        )

                    source_value_type = str(outputs_by_id[source_output].get("valueType") or "any")
                else:
                    source_value_type = "any"

                target_value_type = str(
                    binding.get("targetType") or self._infer_binding_target_type(node, target_field)
                ).strip().lower() or "any"
                if not self._are_binding_types_compatible(source_value_type, target_value_type):
                    raise WorkflowValidationError(
                        f"{prefix} 的来源类型 {source_value_type} 与目标字段类型 {target_value_type} 不兼容。"
                    )

    def _validate_iteration_subgraphs(
        self,
        nodes: list[dict[str, Any]],
        target_node_id: str | None,
    ) -> None:
        """Validate the Dify-style iteration container contract.

        Iteration bodies are separate from the outer DAG. The executor can run
        a body once per item without introducing a cycle into the main canvas.
        Legacy nodes without an ``iteration`` config remain readable until the
        execution migration is complete. Isolated node tests skip this check.
        """
        if target_node_id:
            return

        for node in nodes:
            node_type = str(node.get("type") or "")
            if node_type not in {"iteration", "loop"}:
                continue
            config = node.get("config") or {}
            container = config.get(node_type)
            if container is None:
                continue
            prefix = f"{node_type} node {node.get('title', node.get('id'))}"
            if not isinstance(container, dict):
                raise WorkflowValidationError(f"{prefix}: {node_type} must be an object")

            if node_type == "iteration":
                input_selector = container.get("inputSelector")
                if not isinstance(input_selector, str) or not input_selector.strip():
                    raise WorkflowValidationError(f"{prefix}: inputSelector is required")
            else:
                max_iterations = container.get("maxIterations", 10)
                if not isinstance(max_iterations, int) or isinstance(max_iterations, bool) or not 1 <= max_iterations <= 100:
                    raise WorkflowValidationError(f"{prefix}: maxIterations must be an integer between 1 and 100")
                stop_when = container.get("stopWhen")
                if not isinstance(stop_when, dict) or stop_when.get("operator") not in {
                    "equals", "not_equals", "contains", "truthy", "empty",
                }:
                    raise WorkflowValidationError(f"{prefix}: stopWhen must declare a supported operator")
            output_selector = container.get("outputSelector")
            if not isinstance(output_selector, dict):
                raise WorkflowValidationError(f"{prefix}: outputSelector is required")

            body = container.get("body")
            if not isinstance(body, dict):
                raise WorkflowValidationError(f"{prefix}: body graph is required")
            body_nodes = body.get("nodes")
            body_edges = body.get("edges", [])
            if not isinstance(body_nodes, list) or not body_nodes:
                raise WorkflowValidationError(f"{prefix}: body.nodes must be a non-empty array")
            if not isinstance(body_edges, list):
                raise WorkflowValidationError(f"{prefix}: body.edges must be an array")

            body_ids: set[str] = set()
            for body_node in body_nodes:
                if not isinstance(body_node, dict):
                    raise WorkflowValidationError(f"{prefix}: body.nodes must contain objects")
                body_id = str(body_node.get("id") or "").strip()
                body_type = str(body_node.get("type") or "").strip()
                if not body_id or not body_type:
                    raise WorkflowValidationError(f"{prefix}: body nodes require id and type")
                if body_id in body_ids:
                    raise WorkflowValidationError(f"{prefix}: duplicate body node id {body_id}")
                if body_type in {"start", "webhook", "end", "iteration", "loop"}:
                    raise WorkflowValidationError(f"{prefix}: nested control node {body_id} is not supported")
                if not self.registry.has(body_type):
                    raise WorkflowValidationError(f"{prefix}: body node {body_id} has no handler")
                body_ids.add(body_id)

            in_degree = {body_id: 0 for body_id in body_ids}
            children = {body_id: [] for body_id in body_ids}
            for edge in body_edges:
                if not isinstance(edge, dict):
                    raise WorkflowValidationError(f"{prefix}: body.edges must contain objects")
                source = str(edge.get("source") or "").strip()
                target = str(edge.get("target") or "").strip()
                if source not in body_ids or target not in body_ids:
                    raise WorkflowValidationError(f"{prefix}: body edge references a missing node")
                if source == target:
                    raise WorkflowValidationError(f"{prefix}: body graph cannot self-connect")
                in_degree[target] += 1
                children[source].append(target)

            entry_node_id = str(body.get("entryNodeId") or "").strip()
            root_ids = {body_id for body_id, degree in in_degree.items() if degree == 0}
            if not entry_node_id or entry_node_id not in root_ids:
                raise WorkflowValidationError(f"{prefix}: entryNodeId must point to a body entry node")

            output_node_id = str(output_selector.get("nodeId") or "").strip()
            output_field = str(output_selector.get("output") or "output").strip()
            if output_node_id not in body_ids or not output_field:
                raise WorkflowValidationError(f"{prefix}: outputSelector must point to a body node output")

            queue = list(root_ids)
            visited: list[str] = []
            remaining_degree = dict(in_degree)
            while queue:
                current = queue.pop(0)
                visited.append(current)
                for child in children[current]:
                    remaining_degree[child] -= 1
                    if remaining_degree[child] == 0:
                        queue.append(child)
            if len(visited) != len(body_ids):
                raise WorkflowValidationError(f"{prefix}: body graph contains a cycle")

            if node_type == "iteration":
                parallelism = container.get("parallelism", 1)
                if not isinstance(parallelism, int) or isinstance(parallelism, bool) or parallelism < 1:
                    raise WorkflowValidationError(f"{prefix}: parallelism must be an integer >= 1")
                error_strategy = str(container.get("errorStrategy") or "fail_fast")
                if error_strategy not in {"fail_fast", "continue_on_error"}:
                    raise WorkflowValidationError(f"{prefix}: invalid errorStrategy")

    def _infer_binding_target_type(self, node: dict[str, Any], target_field: str) -> str:
        """Infer direct config-field types; nested paths stay deliberately open."""
        if "." in target_field:
            return "any"
        definition = self.registry.definition(str(node.get("type") or "")) or {}
        field_types = {
            str(field.get("id") or ""): str(field.get("type") or "")
            for field in (definition.get("subBlocks") or [])
            if isinstance(field, dict)
        }
        return {
            "input": "string",
            "textarea": "string",
            "select": "string",
            "dropdown": "string",
            "variable": "string",
            "number": "number",
            "switch": "boolean",
            "json": "object",
            "variables": "array",
            "list": "array",
        }.get(field_types.get(target_field), "any")

    @staticmethod
    def _are_binding_types_compatible(source_type: str, target_type: str) -> bool:
        return source_type in {"", "any"} or target_type in {"", "any"} or source_type == target_type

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
            handles = self._get_condition_source_handles(node)
        elif node_type == "classifier":
            handles = self._get_classifier_source_handles(node)
        elif node_type == "router":
            handles = self._get_router_source_handles(node)
        else:
            handles = self._STATIC_REQUIRED_SOURCE_HANDLE_RULES.get(node_type)
        if handles is not None:
            # ``error`` is a universal failure-branch handle: any node that
            # declares strict branch handles may also declare an error edge.
            handles = handles | {"error"}
        return handles

    def _get_classifier_source_handles(self, node: dict[str, Any]) -> set[str] | None:
        """分类器按已声明的 categories 生成动态分支端口。

        返回分类 id 集合（无 id 时回退到 name）；未声明任何分类时返回 None，
        退化为非严格节点以兼容存量直通连法。与 ClassifierNodeHandler 使用的
        ``selected_handles``（id 优先、name 回退）保持一致。
        """
        import json

        config = node.get("config") or {}
        categories = config.get("categories")
        if isinstance(categories, str) and categories.strip():
            try:
                categories = json.loads(categories)
            except ValueError:
                categories = []
        if categories is None:
            categories = config.get("classes") or []
        handles: set[str] = set()
        if isinstance(categories, list):
            for raw in categories:
                if isinstance(raw, dict):
                    handle = str(
                        raw.get("id") or raw.get("name") or raw.get("label") or ""
                    ).strip()
                    if handle:
                        handles.add(handle)
        return handles or None

    def _get_router_source_handles(self, node: dict[str, Any]) -> set[str] | None:
        """路由器按已声明的 routes 生成动态分支端口，端口 id 为 ``router-{route_id}``。

        未声明 routes 时返回 None，退化为非严格直通节点。与 Copilot 编辑校验
        ``validate_router_handle`` 的归一化句柄一致。
        """
        import json

        config = node.get("config") or {}
        routes = config.get("routes")
        if isinstance(routes, str) and routes.strip():
            try:
                routes = json.loads(routes)
            except ValueError:
                routes = []
        handles: set[str] = set()
        if isinstance(routes, list):
            for raw in routes:
                if isinstance(raw, dict):
                    route_id = str(raw.get("id") or "").strip()
                    if route_id:
                        handles.add(f"router-{route_id}")
        return handles or None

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
