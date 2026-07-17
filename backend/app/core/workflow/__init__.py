"""Workflow execution planning exports and compatibility helpers."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.nodes import create_default_node_registry
from app.core.workflow.planner import ExecutionPlan, GraphPlanner, WorkflowValidationError


def build_runnable_plan(workflow: dict, target_node_id: str | None = None) -> ExecutionPlan:
    """Backward-compatible wrapper for callers that still expect build_runnable_plan()."""
    planner = GraphPlanner(create_default_node_registry())
    return planner.build_plan(
        workflow.get("nodes", []),
        workflow.get("edges", []),
        target_node_id,
    )


async def load_workflow_for_run(
    workflow_id: str, *, session: AsyncSession, workspace_id: str
) -> dict | None:
    """Load a runnable workflow only from the caller's workspace."""
    from app.services.workflow_service import get_workflow_db

    if not workspace_id:
        raise ValueError("缺少工作区上下文")
    return await get_workflow_db(session, workflow_id, tenant_id=workspace_id)


__all__ = [
    "ExecutionPlan",
    "GraphPlanner",
    "WorkflowValidationError",
    "build_runnable_plan",
    "load_workflow_for_run",
]
