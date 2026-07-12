"""Compatibility wrapper for workflow lint helpers."""

from __future__ import annotations

from typing import Any

from app.core.workflow.lint import lint_workflow, workflow_diff


def _lint_workflow(workflow: dict[str, Any]) -> dict[str, Any]:
    return lint_workflow(workflow)


def _workflow_diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    return workflow_diff(before, after)
