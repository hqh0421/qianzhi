"""Parallel fan-out and merge handlers."""

from __future__ import annotations

import json
from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import parse_execution_output


class ParallelNodeHandler(BaseNodeHandler):
    """Marks a fan-out boundary; outgoing canvas edges are branch work."""

    node_type = "parallel"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        branch_count = len([
            edge for edge in context.workflow.get("edges", [])
            if edge.get("source") == context.node.get("id")
        ])
        return NodeExecutionResult(
            output=json.dumps({"branches": branch_count}, ensure_ascii=False),
            inputs=context.inputs,
            outputs={"branches": branch_count, "output": {"branches": branch_count}},
        )


class MergeNodeHandler(BaseNodeHandler):
    """Collect direct branch outputs into a deterministic node-id keyed object."""

    node_type = "merge"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        incoming_ids = [
            str(edge.get("source")) for edge in context.workflow.get("edges", [])
            if edge.get("target") == context.node.get("id") and edge.get("source")
        ]
        merged: dict[str, Any] = {
            node_id: parse_execution_output(context.step_outputs.get(node_id, ""))
            for node_id in incoming_ids
        }
        return NodeExecutionResult(
            output=json.dumps(merged, ensure_ascii=False),
            inputs=context.inputs,
            outputs={"items": merged, "count": len(merged), "output": merged},
        )
