"""AutoLayout — 调用 ELK 统一前后端布局引擎。

现在 `apply_autolayout` 不再使用自研算法，而是通过 subprocess 调用
仓库根目录 `scripts/elk-layout.mjs`，与前端 `components/workflow/utils/elk-layout.ts`
使用完全相同的 ELK 配置，保证 LLM 生成和前端按钮结果一致。
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, List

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

    # 从当前文件向上追溯到仓库根目录，再到 apps/web/scripts
    current_file = Path(__file__).resolve()
    repo_root = current_file.parents[4]  # backend/app/core/workflow -> qianzhi
    script_path = repo_root / "apps" / "web" / "scripts" / "elk-layout.mjs"
    if script_path.exists():
        return str(script_path)

    # 兜底：相对路径（Docker 等场景）
    return "apps/web/scripts/elk-layout.mjs"


def _run_elk_layout(nodes: List[dict], edges: List[dict]) -> Dict[str, dict]:
    """调用 Node 脚本运行 ELK 布局，返回 { node_id: {x, y} }。"""
    script_path = _find_elk_script()

    # 构造输入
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

    payload = {"nodes": input_nodes, "edges": input_edges}

    try:
        result = subprocess.run(
            ["node", script_path],
            input=json.dumps(payload, ensure_ascii=False),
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
    """调用 ELK 布局引擎计算节点位置。"""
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


def apply_autolayout_to_workflow(workflow: dict) -> dict:
    nodes = workflow.get("nodes", [])
    edges = workflow.get("edges", [])
    if not nodes:
        return workflow
    workflow["nodes"] = apply_autolayout(nodes, edges)
    return workflow
