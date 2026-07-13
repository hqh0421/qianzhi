from __future__ import annotations

from typing import Any
from uuid import uuid4

from pydantic import Field, create_model

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult
from app.models.workspace_skill import WorkspaceSkill
from app.repositories.workspace_skill_repository import WorkspaceSkillRepository


class WorkspaceSkillService:
    def __init__(self, session):
        self._repo = WorkspaceSkillRepository(session)

    async def list_skills(self, workspace_id: str, enabled_only: bool = False) -> list[WorkspaceSkill]:
        return await self._repo.list(workspace_id, enabled_only=enabled_only)

    async def save_skill(self, payload: dict[str, Any]) -> WorkspaceSkill:
        record = {
            "id": str(payload.get("id") or uuid4().hex[:16]),
            "workspace_id": str(payload["workspace_id"]).strip(),
            "name": str(payload["name"]).strip(),
            "description": str(payload.get("description") or "").strip(),
            "content": str(payload.get("content") or ""),
            "enabled": bool(payload.get("enabled", True)),
        }
        return await self._repo.upsert(record)

    async def delete_skill(self, workspace_id: str, skill_id: str) -> bool:
        return await self._repo.delete(workspace_id, skill_id)

    def build_load_tool(self, workspace_id: str, skills: list[WorkspaceSkill]) -> AgentToolDefinition | None:
        from app.core.agent.dynamic_tools.executors.skill_executor import (
            apply_skill_params,
            extract_skill_params,
            parse_frontmatter,
        )

        enabled_skills = [skill for skill in skills if skill.enabled]
        if not enabled_skills:
            return None

        skill_names = [skill.name for skill in enabled_skills]
        description_lines = [
            "Load a workspace skill by name and return the full instructions with parameter substitution.",
            "Available skills:",
            *[f"- {skill.name}: {skill.description}" for skill in enabled_skills[:50]],
        ]
        input_model = create_model(
            "LoadUserSkillInput",
            skill_name=(str, Field(description="Exact workspace skill name to load")),
            params=(dict[str, Any], Field(default_factory=dict, description="Optional parameters to substitute in skill content")),
        )

        async def _executor(payload: dict[str, Any], session) -> AgentToolExecutionResult:
            requested_name = str(payload.get("skill_name") or "").strip()
            if not requested_name:
                return AgentToolExecutionResult(
                    ok=False,
                    summary="缺少 skill_name",
                    errors=["skill_name is required"],
                )
            skill = await WorkspaceSkillRepository(session).get_by_name(workspace_id, requested_name)
            if not skill or not skill.enabled:
                return AgentToolExecutionResult(
                    ok=False,
                    summary=f"Skill 不存在: {requested_name}",
                    errors=[f'skill "{requested_name}" not found'],
                )

            # 解析 frontmatter
            metadata, body = parse_frontmatter(skill.content)

            # 参数替换
            params = payload.get("params") or {}
            content = apply_skill_params(body, params)

            available_params = extract_skill_params(body)

            return AgentToolExecutionResult(
                ok=True,
                summary=f"已加载 Skill: {skill.name}",
                data={
                    "skillName": skill.name,
                    "description": skill.description,
                    "content": content,
                    "metadata": metadata,
                    "params": sorted(available_params) if available_params else [],
                },
            )

        return AgentToolDefinition(
            name="load_user_skill",
            title="Load User Skill",
            description="\n".join(description_lines),
            category="skill",
            service="skill",
            input_model=input_model,
            executor=_executor,
            defer_loading=False,
            execute_locally=True,
            params={"workspaceId": workspace_id, "skillNames": skill_names},
            input_schema_override=input_model.model_json_schema(),
        )
