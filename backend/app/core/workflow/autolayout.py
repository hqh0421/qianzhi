"""AutoLayout 算法 — 对齐 Sim 的 DAG 布局引擎（开花式分支布局）。

核心思路：
1. 拓扑排序分配层（column）
2. 识别分支：1-N 连接产生分支，N-1 连接是汇合
3. 按分支分配纵向空间，分支内节点在各自空间内均匀分布
4. 汇合节点取所有来源分支的中心
5. Grid 对齐 + 位置归一化

关键效果：
- 条件节点的多个输出分支"开花"式均匀纵向展开
- 分支的下游节点保持在各自分支的空间内
- 汇合点居中对齐所有来源分支
"""

from __future__ import annotations

from typing import Any, Dict, List, Set, Tuple

# ── 常量（对齐 Sim constants.ts + block-dimensions.ts）──
HORIZONTAL_SPACING = 160
VERTICAL_SPACING = 80
PADDING_X = 150
PADDING_Y = 150
DEFAULT_NODE_WIDTH = 200
DEFAULT_NODE_HEIGHT = 80
MAX_OVERLAP_ITERATIONS = 20
GRID_SIZE = 10

# Handle 位置常量（对齐 Sim block-dimensions.ts HANDLE_POSITIONS）
CONDITION_HANDLE_START_Y = 60
CONDITION_ROW_HEIGHT = 29

# 节点类型
EXCLUDED_NODE_TYPES = {"note"}


def _get_node_dims(node: dict) -> Tuple[float, float]:
    data = node.get("data", {})
    return float(data.get("width", DEFAULT_NODE_WIDTH)), float(data.get("height", DEFAULT_NODE_HEIGHT))


def _build_graph(nodes: List[dict], edges: List[dict]) -> Tuple[Dict[str, Set[str]], Dict[str, Set[str]]]:
    outgoing: Dict[str, Set[str]] = {n["id"]: set() for n in nodes}
    incoming: Dict[str, Set[str]] = {n["id"]: set() for n in nodes}
    for edge in edges:
        src, tgt = edge.get("source", ""), edge.get("target", "")
        if src in outgoing and tgt in incoming:
            outgoing[src].add(tgt)
            incoming[tgt].add(src)
    return outgoing, incoming


def _assign_layers(nodes: List[dict], edges: List[dict]) -> Dict[str, int]:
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


def _assign_branches(
    nodes: List[dict], edges: List[dict], layers: Dict[str, int]
) -> Dict[str, str]:
    """为每个节点分配 branch_id。

    - 根节点 → "main"
    - 1→1 连接 → 子节点继承父节点的 branch
    - 1→N 连接（分支）→ 每个子节点得到唯一 branch（用子节点 ID）
    - N→1 连接（汇合）→ 子节点标记为 "converge"
    """
    outgoing, incoming = _build_graph(nodes, edges)
    node_branch: Dict[str, str] = {}

    # 根节点
    for n in nodes:
        if not incoming.get(n["id"]):
            node_branch[n["id"]] = "main"

    # 按层传播
    sorted_layers = sorted(set(layers.get(n["id"], 0) for n in nodes))
    for layer in sorted_layers:
        layer_nodes = [n for n in nodes if layers.get(n["id"], 0) == layer]
        for node in layer_nodes:
            nid = node["id"]
            if nid not in node_branch:
                continue
            targets = outgoing.get(nid, set())
            if len(targets) <= 1:
                # 1→1：子节点继承父 branch
                for t in targets:
                    if t not in node_branch:
                        node_branch[t] = node_branch[nid]
            else:
                # 1→N：每个子节点得到独立 branch
                for t in targets:
                    if t not in node_branch:
                        node_branch[t] = t  # 用子节点 ID 作为 branch key

    # 处理 N→1 汇合节点
    for n in nodes:
        nid = n["id"]
        if nid in node_branch:
            continue
        srcs = incoming.get(nid, set())
        if not srcs:
            node_branch[nid] = "main"
            continue
        src_branches = {node_branch.get(s, "main") for s in srcs}
        if len(src_branches) == 1:
            node_branch[nid] = src_branches.pop()
        else:
            node_branch[nid] = "converge"

    return node_branch


def _get_source_handle_y(node: dict, edge_index: int = 0, total_branches: int = 1) -> float:
    node_type = node.get("type", "")
    _, h = _get_node_dims(node)
    if node_type == "condition" and total_branches > 1:
        return CONDITION_HANDLE_START_Y + edge_index * CONDITION_ROW_HEIGHT
    return h * 0.50


def _get_target_handle_y(node: dict) -> float:
    _, h = _get_node_dims(node)
    return h * 0.50


def _resolve_overlaps(
    items: List[Tuple[str, float, float, float]], vertical_spacing: float
) -> List[Tuple[str, float, float, float]]:
    result = list(items)
    for _ in range(MAX_OVERLAP_ITERATIONS):
        has_overlap = False
        result.sort(key=lambda x: x[2])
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


def _normalize_positions(nodes: List[dict]) -> None:
    if not nodes:
        return
    min_x = min(n.get("position", {}).get("x", 0) for n in nodes)
    min_y = min(n.get("position", {}).get("y", 0) for n in nodes)
    offset_x = max(0, PADDING_X - min_x)
    offset_y = max(0, PADDING_Y - min_y)
    if offset_x > 0 or offset_y > 0:
        for n in nodes:
            pos = n.get("position", {})
            pos["x"] = pos.get("x", 0) + offset_x
            pos["y"] = pos.get("y", 0) + offset_y


def _snap_to_grid(nodes: List[dict], grid_size: float = GRID_SIZE) -> None:
    if grid_size <= 0:
        return
    for n in nodes:
        pos = n.get("position", {})
        pos["x"] = round(pos.get("x", 0) / grid_size) * grid_size
        pos["y"] = round(pos.get("y", 0) / grid_size) * grid_size


def _count_downstream(node_id: str, outgoing: Dict[str, Set[str]], visited: Set[str]) -> int:
    """计算节点的下游节点总数（用于分配纵向空间权重）。"""
    count = 0
    for t in outgoing.get(node_id, set()):
        if t not in visited:
            visited.add(t)
            count += 1
            count += _count_downstream(t, outgoing, visited)
    return count


def _minimize_crossings(
    nodes_by_layer: Dict[int, List[dict]],
    edges: List[dict],
    all_node_map: Dict[str, dict],
) -> Dict[int, List[dict]]:
    """使用重心法（barycenter heuristic）最小化层内节点排序导致的连线交叉。

    核心思路：
    - 从左到右逐层处理
    - 对每层节点，计算其所有前驱节点（上一层）的平均 Y 位置（重心）
    - 按重心值排序，使连线尽可能平行，减少交叉
    - 对第一层（无前驱），保持原始顺序
    """
    # 构建前驱映射：target → [source_ids]
    predecessors: Dict[str, List[str]] = {}
    for edge in edges:
        src, tgt = edge.get("source", ""), edge.get("target", "")
        if src and tgt:
            predecessors.setdefault(tgt, []).append(src)

    # 逐层处理（从第二层开始，第一层保持原序）
    sorted_layers = sorted(nodes_by_layer.keys())
    for i, layer in enumerate(sorted_layers):
        if i == 0:
            continue  # 第一层无前驱，保持原序

        layer_nodes = nodes_by_layer[layer]
        # 计算每个节点的重心（前驱节点的平均 Y）
        node_barycenter: Dict[str, float] = {}
        for n in layer_nodes:
            nid = n["id"]
            preds = predecessors.get(nid, [])
            if not preds:
                # 无前驱节点，放在中间
                node_barycenter[nid] = 0.0
                continue
            # 计算前驱节点的平均 Y 位置
            pred_ys = []
            for pred_id in preds:
                pred_node = all_node_map.get(pred_id)
                if pred_node and "position" in pred_node:
                    pred_y = pred_node["position"].get("y", 0)
                    pred_h = _get_node_dims(pred_node)[1]
                    pred_ys.append(pred_y + pred_h / 2)  # 中心点
            if pred_ys:
                node_barycenter[nid] = sum(pred_ys) / len(pred_ys)
            else:
                node_barycenter[nid] = 0.0

        # 按重心排序
        layer_nodes.sort(key=lambda n: node_barycenter.get(n["id"], 0.0))
        nodes_by_layer[layer] = layer_nodes

    return nodes_by_layer


def apply_autolayout(
    nodes: List[dict],
    edges: List[dict],
    horizontal_spacing: float = HORIZONTAL_SPACING,
    vertical_spacing: float = VERTICAL_SPACING,
    grid_size: float = GRID_SIZE,
) -> List[dict]:
    """对工作流节点执行自动布局 — 开花式分支分布。

    核心改进：
    - 分支节点（1→N）的子节点均匀纵向分布
    - 分支的下游节点保持在各自分支的空间内
    - 汇合节点（N→1）取来源分支的中心
    - 连线不会穿过其他节点
    """
    layout_nodes = [n for n in nodes if n.get("type") not in EXCLUDED_NODE_TYPES]
    if len(layout_nodes) <= 1:
        return nodes

    # 1. 拓扑排序分层
    layers = _assign_layers(layout_nodes, edges)

    # 2. 构建图 + 分配分支
    outgoing, incoming = _build_graph(layout_nodes, edges)
    node_branch = _assign_branches(layout_nodes, edges, layers)

    # 3. 按层分组
    nodes_by_layer: Dict[int, List[dict]] = {}
    for node in layout_nodes:
        layer = layers.get(node["id"], 0)
        nodes_by_layer.setdefault(layer, []).append(node)

    # 4. 计算 X 位置
    sorted_layers = sorted(nodes_by_layer.keys())
    layer_x: Dict[int, float] = {}
    x = PADDING_X
    for layer in sorted_layers:
        layer_x[layer] = x
        max_w = max(_get_node_dims(n)[0] for n in nodes_by_layer[layer])
        x += max_w + horizontal_spacing

    # 5. 计算 Y 位置 — 按分支分配空间
    all_node_map = {n["id"]: n for n in layout_nodes}
    # target → [(source_id, source_handle)]
    incoming_edges: Dict[str, List[Tuple[str, str | None]]] = {}
    for edge in edges:
        tgt, src = edge.get("target", ""), edge.get("source", "")
        if tgt in all_node_map and src in all_node_map:
            incoming_edges.setdefault(tgt, []).append((src, edge.get("sourceHandle")))

    # 跟踪每个 branch 在每个 layer 占用的 Y 范围
    branch_layer_occupancy: Dict[Tuple[str, int], List[Tuple[float, float]]] = {}

    for layer in sorted_layers:
        layer_nodes = nodes_by_layer[layer]
        dims = [_get_node_dims(n) for n in layer_nodes]

        if layer == 0:
            # Layer 0：简单垂直排列
            y = PADDING_Y
            node_positions: Dict[str, float] = {}
            for n, (w, h) in zip(layer_nodes, dims):
                node_positions[n["id"]] = y
                y += h + vertical_spacing
        else:
            # 按 branch 分组
            branch_nodes: Dict[str, List[Tuple[dict, float]]] = {}
            for n, (w, h) in zip(layer_nodes, dims):
                branch = node_branch.get(n["id"], "main")
                branch_nodes.setdefault(branch, []).append((n, h))

            # 计算每个 branch 需要的总高度
            branch_heights: Dict[str, float] = {}
            for branch, bnodes in branch_nodes.items():
                total_h = sum(h for _, h in bnodes) + vertical_spacing * (len(bnodes) - 1)
                branch_heights[branch] = max(total_h, DEFAULT_NODE_HEIGHT)

            # 分配纵向空间：按来源节点 Y 位置排序分支（减少连线交叉）
            # 计算每个 branch 的来源节点平均 Y 位置
            branch_source_y: Dict[str, float] = {}
            for branch in branch_heights.keys():
                # 找到该 branch 中所有节点的前驱节点
                branch_node_ids = [n["id"] for n, _ in branch_nodes.get(branch, [])]
                pred_ys = []
                for nid in branch_node_ids:
                    for src_id, _ in incoming_edges.get(nid, []):
                        src_node = all_node_map.get(src_id)
                        if src_node and "position" in src_node:
                            src_y = src_node["position"].get("y", 0)
                            src_h = _get_node_dims(src_node)[1]
                            pred_ys.append(src_y + src_h / 2)
                branch_source_y[branch] = sum(pred_ys) / len(pred_ys) if pred_ys else 0.0

            # 按来源 Y 位置排序分支
            sorted_branches = sorted(branch_heights.keys(), key=lambda b: branch_source_y.get(b, 0.0))

            total_height = sum(branch_heights.values()) + vertical_spacing * (len(branch_heights) - 1)
            branch_start_y: Dict[str, float] = {}
            y_offset = PADDING_Y
            for branch in sorted_branches:
                branch_start_y[branch] = y_offset
                y_offset += branch_heights[branch] + vertical_spacing

            # 在每个 branch 的空间内放置节点
            node_positions = {}
            for branch, bnodes in branch_nodes.items():
                start_y = branch_start_y[branch]
                total_bh = branch_heights[branch]
                # 居中放置
                content_h = sum(h for _, h in bnodes) + vertical_spacing * (len(bnodes) - 1)
                cur_y = start_y + (total_bh - content_h) / 2
                for n, h in bnodes:
                    node_positions[n["id"]] = cur_y
                    cur_y += h + vertical_spacing

            # 汇合节点：用 source handle Y 对齐
            for n, (w, h) in zip(layer_nodes, dims):
                nid = n["id"]
                if node_branch.get(nid) != "converge":
                    continue
                src_edges = incoming_edges.get(nid, [])
                if not src_edges:
                    continue
                target_offset = _get_target_handle_y(n)
                best_y = -1.0
                for src_id, _ in src_edges:
                    src_node = all_node_map.get(src_id)
                    if src_node:
                        src_out = outgoing.get(src_id, set())
                        total_b = len(src_out)
                        sorted_tgt = sorted(src_out)
                        eidx = sorted_tgt.index(nid) if nid in sorted_tgt else 0
                        sh_y = src_node.get("position", {}).get("y", PADDING_Y) + \
                            _get_source_handle_y(src_node, eidx, total_b)
                        if sh_y > best_y:
                            best_y = sh_y
                if best_y >= 0:
                    node_positions[nid] = best_y - target_offset

        # 解决重叠
        layer_info = [(n["id"], w, node_positions[n["id"]], h)
                      for n, (w, h) in zip(layer_nodes, dims)]
        layer_info = _resolve_overlaps(layer_info, vertical_spacing)
        for nid, _, ny, _ in layer_info:
            node_positions[nid] = ny

        # 设置 position
        max_w = max(_get_node_dims(n)[0] for n in layer_nodes)
        for n in layer_nodes:
            nid = n["id"]
            w, h = _get_node_dims(n)
            n["position"] = {
                "x": layer_x[layer] + (max_w - w) / 2,
                "y": node_positions[nid],
            }

    # 6. 后处理：多次迭代重心法进一步减少连线交叉
    # 重新构建 nodes_by_layer（此时节点已有 position）
    nodes_by_layer_final: Dict[int, List[dict]] = {}
    for node in layout_nodes:
        layer = layers.get(node["id"], 0)
        nodes_by_layer_final.setdefault(layer, []).append(node)

    # 迭代 3 次重心法排序 + 重新计算 Y 位置
    for _iteration in range(3):
        nodes_by_layer_final = _minimize_crossings(nodes_by_layer_final, edges, all_node_map)

        # 重新计算每层的 Y 位置（保持 X 不变）
        for layer in sorted_layers:
            layer_nodes = nodes_by_layer_final[layer]
            if not layer_nodes:
                continue

            dims = [_get_node_dims(n) for n in layer_nodes]

            # 按 branch 分组
            branch_nodes: Dict[str, List[Tuple[dict, float]]] = {}
            for n, (w, h) in zip(layer_nodes, dims):
                branch = node_branch.get(n["id"], "main")
                branch_nodes.setdefault(branch, []).append((n, h))

            # 计算每个 branch 高度
            branch_heights: Dict[str, float] = {}
            for branch, bnodes in branch_nodes.items():
                total_h = sum(h for _, h in bnodes) + vertical_spacing * (len(bnodes) - 1)
                branch_heights[branch] = max(total_h, DEFAULT_NODE_HEIGHT)

            # 按来源 Y 位置排序分支
            branch_source_y: Dict[str, float] = {}
            for branch in branch_heights.keys():
                branch_node_ids = [n["id"] for n, _ in branch_nodes.get(branch, [])]
                pred_ys = []
                for nid in branch_node_ids:
                    for src_id, _ in incoming_edges.get(nid, []):
                        src_node = all_node_map.get(src_id)
                        if src_node and "position" in src_node:
                            src_y = src_node["position"].get("y", 0)
                            src_h = _get_node_dims(src_node)[1]
                            pred_ys.append(src_y + src_h / 2)
                branch_source_y[branch] = sum(pred_ys) / len(pred_ys) if pred_ys else 0.0

            sorted_branches = sorted(branch_heights.keys(), key=lambda b: branch_source_y.get(b, 0.0))

            # 分配 Y 空间
            total_height = sum(branch_heights.values()) + vertical_spacing * (len(branch_heights) - 1)
            branch_start_y: Dict[str, float] = {}
            y_offset = PADDING_Y
            for branch in sorted_branches:
                branch_start_y[branch] = y_offset
                y_offset += branch_heights[branch] + vertical_spacing

            # 放置节点
            node_positions: Dict[str, float] = {}
            for branch, bnodes in branch_nodes.items():
                start_y = branch_start_y[branch]
                total_bh = branch_heights[branch]
                content_h = sum(h for _, h in bnodes) + vertical_spacing * (len(bnodes) - 1)
                cur_y = start_y + (total_bh - content_h) / 2
                for n, h in bnodes:
                    node_positions[n["id"]] = cur_y
                    cur_y += h + vertical_spacing

            # 解决重叠
            layer_info = [(n["id"], w, node_positions.get(n["id"], 0), h)
                          for n, (w, h) in zip(layer_nodes, dims)]
            layer_info = _resolve_overlaps(layer_info, vertical_spacing)
            for nid, _, ny, _ in layer_info:
                node_positions[nid] = ny

            # 更新 position（X 保持不变）
            for n in layer_nodes:
                nid = n["id"]
                w, h = _get_node_dims(n)
                n["position"] = {
                    "x": layer_x[layer] + (max(_get_node_dims(ln)[0] for ln in layer_nodes) - w) / 2,
                    "y": node_positions[nid],
                }

    # 7. 归一化 + Grid 对齐
    _normalize_positions(layout_nodes)
    _snap_to_grid(layout_nodes, grid_size)

    return nodes


def apply_autolayout_to_workflow(workflow: dict) -> dict:
    nodes = workflow.get("nodes", [])
    edges = workflow.get("edges", [])
    if not nodes:
        return workflow
    workflow["nodes"] = apply_autolayout(nodes, edges)
    return workflow
