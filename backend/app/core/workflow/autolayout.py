"""AutoLayout 算法 — 移植自 Sim 的 DAG 布局引擎。

核心思路：
1. 拓扑排序分配层（column）
2. 同层节点按 Y 排列
3. 跨层按连线对齐
4. 处理分支/循环的特殊布局
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

# ── 常量 ──
HORIZONTAL_SPACING = 240
VERTICAL_SPACING = 80
PADDING_X = 150
PADDING_Y = 150
DEFAULT_NODE_WIDTH = 200
DEFAULT_NODE_HEIGHT = 80
MAX_OVERLAP_ITERATIONS = 20


def _get_node_dims(node: dict) -> Tuple[float, float]:
    """获取节点宽高（从 data 或默认值）。"""
    data = node.get("data", {})
    w = data.get("width", DEFAULT_NODE_WIDTH)
    h = data.get("height", DEFAULT_NODE_HEIGHT)
    return float(w), float(h)


def _build_graph(nodes: List[dict], edges: List[dict]) -> Tuple[Dict[str, Set[str]], Dict[str, Set[str]]]:
    """构建邻接表：outgoing[node_id] = {target_ids}, incoming[node_id] = {source_ids}。"""
    outgoing: Dict[str, Set[str]] = {n["id"]: set() for n in nodes}
    incoming: Dict[str, Set[str]] = {n["id"]: set() for n in nodes}
    for edge in edges:
        src = edge.get("source", "")
        tgt = edge.get("target", "")
        if src in outgoing and tgt in incoming:
            outgoing[src].add(tgt)
            incoming[tgt].add(src)
    return outgoing, incoming


def _assign_layers(nodes: List[dict], edges: List[dict]) -> Dict[str, int]:
    """拓扑排序分配层号。无入边节点在 layer 0。"""
    outgoing, incoming = _build_graph(nodes, edges)
    node_ids = {n["id"] for n in nodes}

    in_degree = {nid: len(incoming[nid]) for nid in node_ids}
    layers: Dict[str, int] = {}

    # 从入度为 0 的节点开始
    queue = [nid for nid, deg in in_degree.items() if deg == 0]
    if not queue and node_ids:
        queue = [next(iter(node_ids))]

    for nid in queue:
        layers[nid] = 0

    processed: Set[str] = set()
    while queue:
        nid = queue.pop(0)
        if nid in processed:
            continue
        processed.add(nid)

        for target in outgoing.get(nid, set()):
            in_degree[target] -= 1
            layers[target] = max(layers.get(target, 0), layers[nid] + 1)
            if in_degree[target] == 0:
                queue.append(target)

    # 未处理的孤立节点
    for nid in node_ids:
        if nid not in layers:
            layers[nid] = 0

    return layers


def _resolve_overlaps(
    nodes_by_layer: Dict[int, List[Tuple[str, float, float, float]]],
    vertical_spacing: float,
) -> None:
    """解决同层节点的垂直重叠。"""
    for _ in range(MAX_OVERLAP_ITERATIONS):
        has_overlap = False
        for layer, layer_nodes in nodes_by_layer.items():
            if len(layer_nodes) < 2:
                continue
            layer_nodes.sort(key=lambda x: x[2])  # 按 y 排序
            for i in range(len(layer_nodes) - 1):
                _, _, y1, h1 = layer_nodes[i]
                nid2, w2, y2, h2 = layer_nodes[i + 1]
                required_y = y1 + h1 + vertical_spacing
                if y2 < required_y:
                    has_overlap = True
                    # 更新原始 nodes 列表中的 y
                    layer_nodes[i + 1] = (nid2, w2, required_y, h2)
        if not has_overlap:
            break


def apply_autolayout(
    nodes: List[dict],
    edges: List[dict],
    horizontal_spacing: float = HORIZONTAL_SPACING,
    vertical_spacing: float = VERTICAL_SPACING,
) -> List[dict]:
    """对工作流节点执行自动布局。

    修改节点的 position.x / position.y，返回更新后的 nodes。
    """
    if len(nodes) <= 1:
        return nodes

    # 拓扑排序分层
    layers = _assign_layers(nodes, edges)

    # 按层分组
    nodes_by_layer: Dict[int, List[dict]] = {}
    for node in nodes:
        layer = layers.get(node["id"], 0)
        nodes_by_layer.setdefault(layer, []).append(node)

    # 计算每层的最大宽度
    layer_max_width: Dict[int, float] = {}
    for layer, layer_nodes in nodes_by_layer.items():
        max_w = max(_get_node_dims(n)[0] for n in layer_nodes)
        layer_max_width[layer] = max_w

    # 计算每层的 X 起始位置（累加宽度 + 间距）
    sorted_layers = sorted(nodes_by_layer.keys())
    layer_x: Dict[int, float] = {}
    x = PADDING_X
    for layer in sorted_layers:
        layer_x[layer] = x
        x += layer_max_width[layer] + horizontal_spacing

    # 计算每层内节点的 Y 位置
    for layer in sorted_layers:
        layer_nodes = nodes_by_layer[layer]
        # 收集 dims
        dims = [_get_node_dims(n) for n in layer_nodes]
        # 先给默认 y
        y = PADDING_Y
        node_y: Dict[str, float] = {}
        for n, (w, h) in zip(layer_nodes, dims):
            node_y[n["id"]] = y
            y += h + vertical_spacing

        # 解决重叠
        layer_info = [(n["id"], w, node_y[n["id"]], h) for n, (w, h) in zip(layer_nodes, dims)]
        _resolve_overlaps({layer: layer_info}, vertical_spacing)
        # 回写 y
        for nid, _, ny, _ in layer_info:
            node_y[nid] = ny

        # 设置 position
        for n in layer_nodes:
            nid = n["id"]
            w, h = _get_node_dims(n)
            n["position"] = {
                "x": layer_x[layer] + (layer_max_width[layer] - w) / 2,
                "y": node_y[nid],
            }

    return nodes


def apply_autolayout_to_workflow(workflow: dict) -> dict:
    """对整个工作流执行自动布局（修改 nodes 的 position）。"""
    nodes = workflow.get("nodes", [])
    edges = workflow.get("edges", [])
    if not nodes:
        return workflow
    workflow["nodes"] = apply_autolayout(nodes, edges)
    return workflow
