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

    async def import_skill(self, payload: dict[str, Any]) -> WorkspaceSkill:
        from app.services.workspace_skill_import_service import WorkspaceSkillImportService

        package = await WorkspaceSkillImportService().download_and_parse(payload)
        source_type = str(payload.get("source_type") or "url").strip()
        source_url = str(payload.get("source_url") or payload.get("registry_url") or "").strip()
        record = {
            "id": str(payload.get("id") or uuid4().hex[:16]),
            "workspace_id": str(payload["workspace_id"]).strip(),
            "name": package.name,
            "description": package.description,
            "content": package.content,
            "source_type": source_type,
            "source_url": source_url,
            "source_ref": package.version or str(payload.get("version") or ""),
            "source_path": package.source_path,
            "version": package.version,
            "content_hash": package.content_hash,
            "package_manifest": package.manifest,
            "package_files": package.files,
            "trust_status": "unverified",
            "enabled": bool(payload.get("enabled", True)),
        }
        return await self._repo.upsert(record)

    async def sync_skill(self, workspace_id: str, skill_id: str) -> WorkspaceSkill:
        skill = await self._repo.get(workspace_id, skill_id)
        if skill is None:
            raise ValueError("Skill 不存在")
        if skill.source_type == "manual":
            raise ValueError("手工创建的 Skill 没有可同步来源")
        source = (skill.package_manifest or {}).get("source") or {}
        payload = {
            "id": skill.id,
            "workspace_id": workspace_id,
            "source_type": skill.source_type,
            "registry_url": source.get("registryUrl") or (skill.source_url if skill.source_type == "skillhub" else ""),
            "namespace": source.get("namespace") or "",
            "slug": source.get("slug") or "",
            "version": source.get("sourceRef") or skill.source_ref or "latest",
            "source_url": source.get("sourceUrl") or (skill.source_url if skill.source_type != "skillhub" else ""),
            "source_path": source.get("sourcePath") or skill.source_path,
            "enabled": skill.enabled,
        }
        return await self.import_skill(payload)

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
            params=(
                dict[str, Any],
                Field(default_factory=dict, description="Optional parameters to substitute in skill content"),
            ),
            resource_path=(
                str | None,
                Field(default=None, description="Optional text resource path from the skill package"),
            ),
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

            resource_path = str(payload.get("resource_path") or "").strip().replace("\\", "/")
            if resource_path:
                package_files = skill.package_files if isinstance(skill.package_files, dict) else {}
                resource_content = package_files.get(resource_path)
                if not isinstance(resource_content, str):
                    return AgentToolExecutionResult(
                        ok=False,
                        summary=f"Skill 资源不存在或不可作为文本加载: {resource_path}",
                        errors=[f'resource "{resource_path}" not found'],
                    )
                return AgentToolExecutionResult(
                    ok=True,
                    summary=f"已加载 Skill 资源: {skill.name}/{resource_path}",
                    data={
                        "skillName": skill.name,
                        "resourcePath": resource_path,
                        "content": resource_content,
                        "contentHash": skill.content_hash,
                    },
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
                    "version": skill.version,
                    "sourceType": skill.source_type,
                    "contentHash": skill.content_hash,
                    "resources": sorted((skill.package_files or {}).keys()),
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
