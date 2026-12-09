"""AutoLayout — 调用 ELK 统一前后端布局引擎。

现在 `apply_autolayout` 不再使用自研算法，而是通过 subprocess 调用
仓库根目录 `scripts/elk-layout.mjs`，与前端 `components/workflow/utils/elk-layout.ts`
使用完全相同的 ELK 配置，保证 LLM 生成和前端按钮结果一致。
"""

from __future__ import annotations

import json
import os
import subprocess
from copy import deepcopy
from pathlib import Path
from typing import Dict, List

from app.libs.logging import get_logger

logger = get_logger("workflow.autolayout")

DEFAULT_NODE_WIDTH = 200
DEFAULT_NODE_HEIGHT = 80


def _get_node_dims(node: dict) -> tuple[float, float]:
    data = node.get("data", {})
    width = float(data.get("width", DEFAULT_NODE_WIDTH))
    height = float(data.get("height", DEFAULT_NODE_HEIGHT))
    return width, height


def _find_elk_script() -> str:
    """定位 ELK 布局脚本路径。"""
    # 优先使用环境变量
    if path := os.environ.get("QIANZHI_ELK_LAYOUT_SCRIPT"):
        return path

    # 从当前文件向上追溯到仓库根目录，再到 frontend/scripts
    current_file = Path(__file__).resolve()
    repo_root = current_file.parents[4]  # backend/app/core/workflow -> qianzhi
    script_path = repo_root / "frontend" / "scripts" / "elk-layout.mjs"
    if script_path.exists():
        return str(script_path)

    # 兜底：相对路径（Docker 等场景）
    return "frontend/scripts/elk-layout.mjs"


def _build_elk_payload(nodes: List[dict], edges: List[dict]) -> tuple[str, str]:
    """构造 ELK 脚本输入（sync/async 两个 runner 共用）。"""
    script_path = _find_elk_script()
    input_nodes = []
    for node in nodes:
        width, height = _get_node_dims(node)
        input_nodes.append({
            "id": node["id"],
            "type": node.get("type", "workflow-block"),
            "blockType": node.get("data", {}).get("blockType") or node.get("type", ""),
            "width": width,
            "height": height,
        })
    input_edges = [
        {
            "id": edge.get("id", f"{edge.get('source')}-{edge.get('target')}"),
            "source": edge.get("source", ""),
            "target": edge.get("target", ""),
            "sourceHandle": edge.get("sourceHandle"),
        }
        for edge in edges
    ]
    payload = json.dumps({"nodes": input_nodes, "edges": input_edges}, ensure_ascii=False)
    return payload, script_path


async def _run_elk_layout_async(nodes: List[dict], edges: List[dict]) -> Dict[str, dict]:
    """调用 Node 脚本运行 ELK 布局（异步子进程——v3.0.1 P2/A2）。

    同步 ``subprocess.run`` 会把事件循环冻结至多 30s（autolayout 路由与
    edit_workflow 工具链都在循环内）；``create_subprocess_exec`` + ``wait_for``
    保持超时语义，等待期间让出循环。
    """
    import asyncio

    payload, script_path = _build_elk_payload(nodes, edges)

    try:
        process = await asyncio.create_subprocess_exec(
            "node",
            script_path,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(Path(script_path).parent.parent),  # repo root
        )
    except FileNotFoundError as e:
        logger.error("Node.js not found, cannot run ELK layout: %s", e)
        raise RuntimeError("Node.js is required for ELK autolayout") from e

    try:
        stdout, stderr = await asyncio.wait_for(
            process.communicate(payload.encode("utf-8")), timeout=30
        )
    except asyncio.TimeoutError as e:
        process.kill()
        logger.error("ELK layout timeout: %s", e)
        raise RuntimeError("ELK layout timeout") from e

    stdout_text = stdout.decode("utf-8", errors="replace")
    stderr_text = stderr.decode("utf-8", errors="replace")
    if process.returncode != 0:
        logger.error("ELK layout failed: %s", stderr_text)
        raise RuntimeError(f"ELK layout failed: {stderr_text}")

    try:
        return json.loads(stdout_text)
    except json.JSONDecodeError as e:
        logger.error("ELK layout output is not valid JSON: %s", stdout_text)
        raise RuntimeError("ELK layout output is not valid JSON") from e


def _run_elk_layout(nodes: List[dict], edges: List[dict]) -> Dict[str, dict]:
    """调用 Node 脚本运行 ELK 布局（同步形态——仅限线程池/worker 上下文调用）。"""
    payload, script_path = _build_elk_payload(nodes, edges)

    try:
        result = subprocess.run(
            ["node", script_path],
            input=payload,
            capture_output=True,
            text=True,
            timeout=30,
            cwd=str(Path(script_path).parent.parent),  # repo root
        )
    except FileNotFoundError as e:
        logger.error("Node.js not found, cannot run ELK layout: %s", e)
        raise RuntimeError("Node.js is required for ELK autolayout") from e
    except subprocess.TimeoutExpired as e:
        logger.error("ELK layout timeout: %s", e)
        raise RuntimeError("ELK layout timeout") from e

    if result.returncode != 0:
        logger.error("ELK layout failed: %s", result.stderr)
        raise RuntimeError(f"ELK layout failed: {result.stderr}")

    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as e:
        logger.error("ELK layout output is not valid JSON: %s", result.stdout)
        raise RuntimeError("ELK layout output is not valid JSON") from e


def apply_autolayout(
    nodes: List[dict],
    edges: List[dict],
    horizontal_spacing: float = 160,  # 保留参数签名，但不再使用
    vertical_spacing: float = 80,
    grid_size: float = 10,
) -> List[dict]:
    """调用 ELK 布局引擎计算节点位置（同步形态——仅限线程池/worker 上下文）。"""
    if len(nodes) <= 1:
        return nodes

    try:
        positions = _run_elk_layout(nodes, edges)
    except Exception:
        logger.exception("ELK layout failed, falling back to original positions")
        return nodes

    for node in nodes:
        pos = positions.get(node["id"])
        if pos:
            node["position"] = {"x": pos["x"], "y": pos["y"]}

    return nodes


async def apply_autolayout_async(
    nodes: List[dict],
    edges: List[dict],
    horizontal_spacing: float = 160,  # 保留参数签名，但不再使用
    vertical_spacing: float = 80,
    grid_size: float = 10,
) -> List[dict]:
    """ELK 布局（异步子进程形态——事件循环上下文用这个，v3.0.1 P2）。"""
    if len(nodes) <= 1:
        return nodes

    try:
        positions = await _run_elk_layout_async(nodes, edges)
    except Exception:
        logger.exception("ELK layout failed, falling back to original positions")
        return nodes

    for node in nodes:
        pos = positions.get(node["id"])
        if pos:
            node["position"] = {"x": pos["x"], "y": pos["y"]}

    return nodes


def apply_autolayout_to_workflow(workflow: dict) -> dict:
    nodes = workflow.get("nodes", [])
    edges = workflow.get("edges", [])
    if not nodes:
        return workflow
    workflow["nodes"] = apply_autolayout(nodes, edges)
    return workflow


def get_targeted_layout_impact(before: dict, after: dict) -> dict[str, list[str]]:
    """Return the graph region affected by an edit, following Sim's targeted-layout boundary."""
    before_nodes = {str(node.get("id")): node for node in before.get("nodes", []) if node.get("id")}
    after_nodes = {str(node.get("id")): node for node in after.get("nodes", []) if node.get("id")}
    before_edges = {_edge_signature(edge) for edge in before.get("edges", [])}
    after_edges = {_edge_signature(edge) for edge in after.get("edges", [])}

    layout_node_ids = sorted(set(after_nodes) - set(before_nodes))
    resized_node_ids = sorted(
        node_id
        for node_id in set(before_nodes) & set(after_nodes)
        if _get_node_dims(before_nodes[node_id]) != _get_node_dims(after_nodes[node_id])
        or any(
            before_nodes[node_id].get(field) != after_nodes[node_id].get(field)
            for field in ("type", "title", "description", "config")
        )
    )
    changed_edges = before_edges ^ after_edges
    shift_source_node_ids = sorted({source for source, _, _, _ in changed_edges if source in after_nodes})
    return {
        "layoutNodeIds": layout_node_ids,
        "resizedNodeIds": resized_node_ids,
        "shiftSourceNodeIds": shift_source_node_ids,
    }


def apply_targeted_autolayout(before: dict, after: dict) -> dict:
    """Layout only the changed graph region (同步形态——仅限线程池/worker 上下文）。"""
    impact = get_targeted_layout_impact(before, after)
    seeds = (
        set(impact["layoutNodeIds"]) | set(impact["resizedNodeIds"]) | set(impact["shiftSourceNodeIds"])
    )
    if not seeds or len(after.get("nodes", [])) <= 1:
        return after

    nodes = after.get("nodes", [])
    edges = after.get("edges", [])
    node_ids = {str(node.get("id")) for node in nodes if node.get("id")}
    successors: dict[str, set[str]] = {node_id: set() for node_id in node_ids}
    predecessors: dict[str, set[str]] = {node_id: set() for node_id in node_ids}
    for edge in edges:
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if source in node_ids and target in node_ids:
            successors[source].add(target)
            predecessors[target].add(source)

    affected = set(seeds)
    queue = list(seeds)
    while queue:
        current = queue.pop()
        for target in successors.get(current, ()):
            if target not in affected:
                affected.add(target)
                queue.append(target)

    try:
        calculated = _run_elk_layout(nodes, edges)
    except Exception:
        logger.exception("Targeted ELK layout failed, falling back to original positions")
        return after

    # Anchor the changed region to unchanged upstream nodes.  Averaging multiple
    # boundaries keeps parallel branches stable without trusting model positions.
    boundary_ids = sorted({
        source
        for target in affected
        for source in predecessors.get(target, ())
        if source not in affected and source in calculated
    })
    node_by_id = {str(node.get("id")): node for node in nodes if node.get("id")}
    offsets: list[tuple[float, float]] = []
    for node_id in boundary_ids:
        old_position = node_by_id[node_id].get("position") or {}
        new_position = calculated.get(node_id) or {}
        if "x" in old_position and "y" in old_position and "x" in new_position and "y" in new_position:
            offsets.append((
                float(old_position["x"]) - float(new_position["x"]),
                float(old_position["y"]) - float(new_position["y"]),
            ))
    offset_x = sum(item[0] for item in offsets) / len(offsets) if offsets else 0.0
    offset_y = sum(item[1] for item in offsets) / len(offsets) if offsets else 0.0

    result = deepcopy(after)
    for node in result.get("nodes", []):
        node_id = str(node.get("id") or "")
        position = calculated.get(node_id)
        if node_id in affected and position:
            node["position"] = {"x": position["x"] + offset_x, "y": position["y"] + offset_y}
    return result


def _edge_signature(edge: dict) -> tuple[str, str, str, str]:
    return (
        str(edge.get("source") or ""),
        str(edge.get("target") or ""),
        str(edge.get("sourceHandle") or ""),
        str(edge.get("targetHandle") or ""),
    )


async def apply_targeted_autolayout_async(before: dict, after: dict) -> dict:
    """Layout only the changed graph region（异步子进程形态——事件循环上下文用这个，v3.0.1 P2）。

    与 :func:`apply_targeted_autolayout` 同一算法；仅 ELK 调用换异步子进程
    （两处主体保持对齐，重构抽共享随后续批次）。
    """

    impact = get_targeted_layout_impact(before, after)
    seeds = (
        set(impact["layoutNodeIds"]) | set(impact["resizedNodeIds"]) | set(impact["shiftSourceNodeIds"])
    )
    if not seeds or len(after.get("nodes", [])) <= 1:
        return after

    nodes = after.get("nodes", [])
    edges = after.get("edges", [])
    node_ids = {str(node.get("id")) for node in nodes if node.get("id")}
    successors: dict[str, set[str]] = {node_id: set() for node_id in node_ids}
    predecessors: dict[str, set[str]] = {node_id: set() for node_id in node_ids}
    for edge in edges:
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if source in node_ids and target in node_ids:
            successors[source].add(target)
            predecessors[target].add(source)

    affected = set(seeds)
    queue = list(seeds)
    while queue:
        current = queue.pop()
        for target in successors.get(current, ()):
            if target not in affected:
                affected.add(target)
                queue.append(target)

    try:
        calculated = await _run_elk_layout_async(nodes, edges)
    except Exception:
        logger.exception("Targeted ELK layout failed, falling back to original positions")
        return after

    boundary_ids = sorted({
        source
        for target in affected
        for source in predecessors.get(target, ())
        if source not in affected and source in calculated
    })
    node_by_id = {str(node.get("id")): node for node in nodes if node.get("id")}
    offsets: list[tuple[float, float]] = []
    for node_id in boundary_ids:
        old_position = node_by_id[node_id].get("position") or {}
        new_position = calculated.get(node_id) or {}
        if "x" in old_position and "y" in old_position and "x" in new_position and "y" in new_position:
            offsets.append((
                float(old_position["x"]) - float(new_position["x"]),
                float(old_position["y"]) - float(new_position["y"]),
            ))
    offset_x = sum(item[0] for item in offsets) / len(offsets) if offsets else 0.0
    offset_y = sum(item[1] for item in offsets) / len(offsets) if offsets else 0.0

    result = deepcopy(after)
    for node in result.get("nodes", []):
        node_id = str(node.get("id") or "")
        position = calculated.get(node_id)
        if node_id in affected and position:
            node["position"] = {"x": position["x"] + offset_x, "y": position["y"] + offset_y}
    return result
