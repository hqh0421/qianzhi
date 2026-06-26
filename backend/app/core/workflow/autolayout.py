"""AutoLayout 算法 — 对齐 Sim 的 DAG 布局引擎。

核心思路：
1. 拓扑排序分配层（column）
2. 同层节点按 Y 排列
3. 跨层按连线 handle 位置对齐（对齐 Sim getSourceHandleYOffset）
4. 处理分支/循环的特殊布局
5. Grid 对齐 + 位置归一化

对齐维度：
- assignLayers: 拓扑排序分层 ✅
- calculatePositions: handle-to-handle 对齐 ✅（新增）
- resolveVerticalOverlaps: 迭代重叠解决 ✅
- normalizePositions: 位置归一化 ✅（新增）
- snapNodesToGrid: Grid 对齐 ✅（新增）
"""

from __future__ import annotations

from typing import Any, Dict, List, Set, Tuple

# ── 常量（对齐 Sim constants.ts + block-dimensions.ts）──
HORIZONTAL_SPACING = 180          # Sim: DEFAULT_HORIZONTAL_SPACING = 180
VERTICAL_SPACING = 80             # Sim: DEFAULT_VERTICAL_SPACING = 80
PADDING_X = 150                   # Sim: ROOT_PADDING_X = 150
PADDING_Y = 150                   # Sim: ROOT_PADDING_Y = 150
DEFAULT_NODE_WIDTH = 200
DEFAULT_NODE_HEIGHT = 80
MAX_OVERLAP_ITERATIONS = 20       # Sim: MAX_OVERLAP_ITERATIONS = 20
GRID_SIZE = 10                    # Sim: gridSize（可配置）

# Handle 位置常量（对齐 Sim block-dimensions.ts HANDLE_POSITIONS）
CONDITION_HANDLE_START_Y = 60     # condition 分支 handle 起始 Y
CONDITION_ROW_HEIGHT = 29         # condition 每行高度

# 节点类型（对齐 Sim AUTO_LAYOUT_EXCLUDED_TYPES）
EXCLUDED_NODE_TYPES = {"note"}


def _get_node_dims(node: dict) -> Tuple[float, float]:
    """获取节点宽高（从 data 或默认值）。"""
    data = node.get("data", {})
    w = data.get("width", DEFAULT_NODE_WIDTH)
    h = data.get("height", DEFAULT_NODE_HEIGHT)
    return float(w), float(h)


def _build_graph(
    nodes: List[dict], edges: List[dict]
) -> Tuple[Dict[str, Set[str]], Dict[str, Set[str]]]:
    """构建邻接表。"""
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

    for nid in node_ids:
        if nid not in layers:
            layers[nid] = 0
    return layers


def _get_source_handle_y(node: dict, edge_index: int = 0, total_branches: int = 1) -> float:
    """计算 source (输出) handle 的 Y 偏移（对齐 Sim getSourceHandleYOffset）。

    condition 节点的每个分支有独立的 handle 位置：
    - 第一个分支：CONDITION_HANDLE_START_Y
    - 后续分支：CONDITION_HANDLE_START_Y + index * CONDITION_ROW_HEIGHT
    - 非 condition 节点：节点高度的 50%（居中，与 input handle 对称）
    """
    node_type = node.get("type", "")
    _, h = _get_node_dims(node)
    if node_type == "condition" and total_branches > 1:
        return CONDITION_HANDLE_START_Y + edge_index * CONDITION_ROW_HEIGHT
    return h * 0.50


def _get_target_handle_y(node: dict, input_index: int = 0) -> float:
    """计算 target (输入) handle 的 Y 偏移。

    前端 workflow-block.tsx 中 input handle 统一定位在 top: 50%（居中）。
    """
    _, h = _get_node_dims(node)
    return h * 0.50


def _resolve_overlaps(
    layer_nodes: List[Tuple[str, float, float, float]],
    vertical_spacing: float,
) -> List[Tuple[str, float, float, float]]:
    """解决同层节点的垂直重叠，返回修正后的列表。"""
    result = list(layer_nodes)
    for _ in range(MAX_OVERLAP_ITERATIONS):
        has_overlap = False
        result.sort(key=lambda x: x[2])  # 按 y 排序
        for i in range(len(result) - 1):
            _, _, y1, h1 = result[i]
            nid2, w2, y2, h2 = result[i + 1]
            required_y = y1 + h1 + vertical_spacing
            if y2 < required_y:
                has_overlap = True
                result[i + 1] = (nid2, w2, required_y, h2)
        if not has_overlap:
            break
    return result


def _normalize_positions(nodes: List[dict]) -> Tuple[float, float]:
    """归一化位置：确保所有节点坐标 >= padding，返回 (min_x, min_y)。"""
    if not nodes:
        return 0.0, 0.0
    min_x = min(n.get("position", {}).get("x", 0) for n in nodes)
    min_y = min(n.get("position", {}).get("y", 0) for n in nodes)
    offset_x = max(0, PADDING_X - min_x)
    offset_y = max(0, PADDING_Y - min_y)
    if offset_x > 0 or offset_y > 0:
        for n in nodes:
            pos = n.get("position", {})
            pos["x"] = pos.get("x", 0) + offset_x
            pos["y"] = pos.get("y", 0) + offset_y
    return min_x + offset_x, min_y + offset_y


def _snap_to_grid(nodes: List[dict], grid_size: float = GRID_SIZE) -> None:
    """将所有节点坐标对齐到 grid（对齐 Sim snapNodesToGrid）。"""
    if grid_size <= 0:
        return
    for n in nodes:
        pos = n.get("position", {})
        pos["x"] = round(pos.get("x", 0) / grid_size) * grid_size
        pos["y"] = round(pos.get("y", 0) / grid_size) * grid_size


def apply_autolayout(
    nodes: List[dict],
    edges: List[dict],
    horizontal_spacing: float = HORIZONTAL_SPACING,
    vertical_spacing: float = VERTICAL_SPACING,
    grid_size: float = GRID_SIZE,
) -> List[dict]:
    """对工作流节点执行自动布局（对齐 Sim layoutBlocksCore）。

    流程：
    1. 拓扑排序分层
    2. 按层计算 X 位置（累加宽度 + 间距）
    3. 按层计算 Y 位置（handle-to-handle 对齐）
    4. 解决重叠
    5. 归一化 + Grid 对齐
    """
    # 排除 note 等不需要布局的节点
    layout_nodes = [n for n in nodes if n.get("type") not in EXCLUDED_NODE_TYPES]
    if len(layout_nodes) <= 1:
        return nodes

    # 1. 拓扑排序分层
    layers = _assign_layers(layout_nodes, edges)

    # 2. 构建邻接表（用于 handle 对齐）
    outgoing, _ = _build_graph(layout_nodes, edges)

    # 3. 按层分组
    nodes_by_layer: Dict[int, List[dict]] = {}
    for node in layout_nodes:
        layer = layers.get(node["id"], 0)
        nodes_by_layer.setdefault(layer, []).append(node)

    # 4. 计算每层的最大宽度
    layer_max_width: Dict[int, float] = {}
    for layer, layer_nodes in nodes_by_layer.items():
        max_w = max(_get_node_dims(n)[0] for n in layer_nodes)
        layer_max_width[layer] = max_w

    # 5. 计算每层的 X 起始位置
    sorted_layers = sorted(nodes_by_layer.keys())
    layer_x: Dict[int, float] = {}
    x = PADDING_X
    for layer in sorted_layers:
        layer_x[layer] = x
        x += layer_max_width[layer] + horizontal_spacing

    # 6. 计算 Y 位置（handle-to-handle 对齐）
    #    对齐 Sim calculatePositions：根据 source handle Y 位置对齐目标节点
    all_node_map = {n["id"]: n for n in layout_nodes}
    # 构建 edge 索引：target → [(source, source_handle)]
    incoming_edges: Dict[str, List[Tuple[str, str | None]]] = {}
    for edge in edges:
        tgt = edge.get("target", "")
        src = edge.get("source", "")
        if tgt in all_node_map and src in all_node_map:
            incoming_edges.setdefault(tgt, []).append((src, edge.get("sourceHandle")))

    for layer in sorted_layers:
        layer_nodes = nodes_by_layer[layer]
        dims = [_get_node_dims(n) for n in layer_nodes]

        if layer == 0:
            # layer 0：从 padding.y 开始，无 handle 对齐
            y = PADDING_Y
            node_positions: Dict[str, float] = {}
            for n, (w, h) in zip(layer_nodes, dims):
                node_positions[n["id"]] = y
                y += h + vertical_spacing
        else:
            # 非 layer 0：根据 source handle Y 位置对齐（对齐 Sim）
            node_positions = {}
            for n, (w, h) in zip(layer_nodes, dims):
                nid = n["id"]
                src_edges = incoming_edges.get(nid, [])

                if src_edges:
                    # 找到最佳 source handle Y，然后减去 target input handle 偏移
                    # 使得 target 的 input handle 与 source 的 output handle 在同一 Y
                    best_y = -1.0
                    for src_id, _src_handle in src_edges:
                        src_node = all_node_map.get(src_id)
                        if src_node:
                            src_outgoing = outgoing.get(src_id, set())
                            total_branches = len(src_outgoing)
                            sorted_targets = sorted(src_outgoing)
                            edge_idx = sorted_targets.index(nid) if nid in sorted_targets else 0
                            source_handle_y = src_node.get("position", {}).get("y", PADDING_Y) + \
                                _get_source_handle_y(src_node, edge_idx, total_branches)
                            if source_handle_y > best_y:
                                best_y = source_handle_y

                    if best_y >= 0:
                        # target_node.y = source_handle_y - target_input_handle_offset
                        # 这样 target 的 input handle 恰好对齐 source 的 output handle
                        target_input_offset = _get_target_handle_y(n, input_index=0)
                        node_positions[nid] = best_y - target_input_offset
                    else:
                        node_positions[nid] = PADDING_Y
                else:
                    node_positions[nid] = PADDING_Y

        # 解决重叠
        layer_info = [(n["id"], w, node_positions[n["id"]], h)
                      for n, (w, h) in zip(layer_nodes, dims)]
        layer_info = _resolve_overlaps(layer_info, vertical_spacing)
        for nid, _, ny, _ in layer_info:
            node_positions[nid] = ny

        # 设置 position
        for n in layer_nodes:
            nid = n["id"]
            w, h = _get_node_dims(n)
            n["position"] = {
                "x": layer_x[layer] + (layer_max_width[layer] - w) / 2,
                "y": node_positions[nid],
            }

    # 7. 归一化位置（对齐 Sim normalizePositions）
    _normalize_positions(layout_nodes)

    # 8. Grid 对齐（对齐 Sim snapNodesToGrid）
    _snap_to_grid(layout_nodes, grid_size)

    return nodes


def apply_autolayout_to_workflow(workflow: dict) -> dict:
    """对整个工作流执行自动布局（修改 nodes 的 position）。"""
    nodes = workflow.get("nodes", [])
    edges = workflow.get("edges", [])
    if not nodes:
        return workflow
    workflow["nodes"] = apply_autolayout(nodes, edges)
    return workflow
