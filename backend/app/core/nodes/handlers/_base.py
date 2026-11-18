"""节点处理器基类和共享工具函数。"""

from __future__ import annotations

import json
from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.utils import (  # noqa: F401 —— coerce_bool 供兄弟 handler 经 _base 引用
    coerce_bool,
    get_upstream_output,
)


class BaseNodeHandler:
    node_type = ""

    def config(self, context: NodeExecutionContext) -> dict:
        resolved = context.inputs.get("resolvedConfig")
        return resolved if isinstance(resolved, dict) else context.node.get("config", {}) or {}

    def resolved_config(self, context: NodeExecutionContext) -> dict:
        return self.config(context)

    def upstream(self, context: NodeExecutionContext) -> str:
        upstream = context.inputs.get("upstreamOutput")
        if isinstance(upstream, str):
            return upstream
        return get_upstream_output(
            context.node["id"],
            context.step_outputs,
            context.workflow.get("edges", []),
        )


class StaticMessageNodeHandler(BaseNodeHandler):
    node_type = "static"
    message = "节点执行完成。"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        return NodeExecutionResult(output=f"{context.node['title']}：{self.message}")


def parse_json_or_dict(value: Any) -> dict[str, Any]:
    """解析 JSON 字符串或 dict，兼容多种输入格式。"""
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
            if isinstance(parsed, dict):
                return parsed
        except (json.JSONDecodeError, TypeError):
            pass
    return {}


def default_headers() -> dict[str, str]:
    """对齐 Sim: 自动添加默认 headers。"""
    return {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
        ),
        "Accept": "*/*",
        "Accept-Encoding": "gzip, deflate, br",
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
    }


def coerce_float(value: Any, fallback: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback
