"""Routing contracts for the workspace-agent entrypoint."""

from __future__ import annotations

from typing import Literal

from app.schemas.model import BaseSchema


class WorkspaceAgentRouteDecision(BaseSchema):
    execution_mode: Literal["specialist", "supervisor"] = "supervisor"
    target_agent: Literal["research", "knowledge", "rpa", "file", "data"] | None = None
    needs_review: bool = True
    reason: str = "supervisor_fallback"
    confidence: float = 0.0
