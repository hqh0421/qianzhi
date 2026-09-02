"""Resolve workspace model bindings for agent responsibilities."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.identity import Workspace
from app.services.model_service import ModelConfigService


AgentModelRole = Literal["main", "planner", "executor", "reviewer"]


@dataclass(frozen=True)
class ResolvedRoleModel:
    config: Any
    inherited: bool
    role: AgentModelRole
    requested_model_id: str = ""


async def resolve_role_model(
    session: AsyncSession | None,
    workspace_id: str | None,
    role: AgentModelRole,
    default_config: Any,
) -> ResolvedRoleModel:
    if session is None or not workspace_id:
        return ResolvedRoleModel(default_config, True, role)
    workspace = await session.get(Workspace, workspace_id)
    policy = (workspace.agent_model_policy if workspace else {}) or {}
    requested_id = str(policy.get(f"{role}_model_id") or policy.get(f"{role}ModelId") or "")
    if requested_id:
        selected = await ModelConfigService(session).get_config_by_id(requested_id, workspace_id, "llm")
        if selected is not None:
            return ResolvedRoleModel(selected, False, role, requested_id)
    return ResolvedRoleModel(default_config, True, role, requested_id)


async def load_agent_model_policy(session: AsyncSession | None, workspace_id: str | None) -> dict:
    if session is None or not workspace_id:
        return {}
    workspace = await session.get(Workspace, workspace_id)
    return dict((workspace.agent_model_policy if workspace else {}) or {})
