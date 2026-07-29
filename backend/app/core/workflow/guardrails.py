"""Central workflow validation gates used before persistence or confirmation."""

from __future__ import annotations

from typing import Any

from app.core.nodes import create_default_node_registry
from app.core.workflow.lint import lint_workflow
from app.core.workflow.planner import GraphPlanner, WorkflowValidationError


class WorkflowGateError(ValueError):
    """Raised when a workflow violates platform invariants."""

    def __init__(self, message: str, report: dict[str, Any] | None = None):
        super().__init__(message)
        self.report = report or {}


def validate_workflow_for_persistence(
    workflow: dict[str, Any],
    *,
    reject_lint: bool = True,
) -> dict[str, Any]:
    """Validate graph invariants before any workflow state is persisted."""
    nodes = workflow.get("nodes", [])
    edges = workflow.get("edges", [])
    report: dict[str, Any] = {
        "workflowId": workflow.get("id"),
        "nodeCount": len(nodes),
        "edgeCount": len(edges),
        "dagErrors": [],
        "lint": {},
    }

    try:
        GraphPlanner(create_default_node_registry()).build_plan(nodes, edges)
    except WorkflowValidationError as exc:
        report["dagErrors"] = [str(exc)]
        raise WorkflowGateError(f"工作流结构无效：{exc}", report) from exc

    lint = lint_workflow(workflow)
    report["lint"] = lint
    if reject_lint and lint.get("hasIssues"):
        raise WorkflowGateError("工作流 lint 校验失败：" + _format_lint_errors(lint), report)

    return report


def _format_lint_errors(lint: dict[str, Any]) -> str:
    parts: list[str] = []
    if lint.get("orphanBlocks"):
        names = ", ".join(_item_name(item) for item in lint["orphanBlocks"][:5])
        parts.append(f"未接入主路径节点：{names}")
    if lint.get("deadEndBlocks"):
        names = ", ".join(_item_name(item) for item in lint["deadEndBlocks"][:5])
        parts.append(f"无法流向结束节点：{names}")
    if lint.get("danglingEdges"):
        refs = ", ".join(f'{item.get("source")}->{item.get("target")}' for item in lint["danglingEdges"][:5])
        parts.append(f"悬挂连线：{refs}")
    if lint.get("invalidReferences"):
        refs = ", ".join(
            f'{item.get("nodeId")} 引用 {item.get("reference")} ({item.get("reason", "invalid")})'
            for item in lint["invalidReferences"][:5]
        )
        parts.append(f"无效变量引用：{refs}")
    if lint.get("redundantEdges"):
        refs = ", ".join(
            (
                f'{item.get("source")}[{item.get("sourceHandle") or "-"}]'
                f'->{item.get("target")}[{item.get("targetHandle") or "-"}]'
                f' (edgeId={item.get("edgeId") or "-"})'
            )
            for item in lint["redundantEdges"][:5]
        )
        parts.append(f"绕过/冗余连线：{refs}")
    return "；".join(parts) if parts else "存在未知 lint 问题"


def _item_name(item: dict[str, Any]) -> str:
    return str(item.get("blockName") or item.get("blockId") or item)
