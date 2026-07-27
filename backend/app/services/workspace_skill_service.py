from __future__ import annotations

from typing import Any
from uuid import uuid4

from pydantic import Field, create_model
from sqlalchemy import select

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult
from app.models.workspace_skill import WorkspaceSkill
from app.repositories.workspace_skill_repository import WorkspaceSkillRepository
from app.services.workspace_skill_import_service import (
    ImportedSkillPackage,
    WorkspaceSkillImportService,
    create_legacy_skill_package,
    create_manual_skill_package,
    parse_skill_package,
)
from app.services.workspace_skill_runner_service import WorkspaceSkillRunnerService, get_skill_execution_config
from app.services.workspace_skill_storage_service import WorkspaceSkillStorageService


class WorkspaceSkillService:
    def __init__(self, session):
        self._session = session
        self._repo = WorkspaceSkillRepository(session)
        self._storage = WorkspaceSkillStorageService()

    async def list_skills(self, workspace_id: str, enabled_only: bool = False) -> list[WorkspaceSkill]:
        from app.services.builtin_skill_service import BuiltinSkillService

        await BuiltinSkillService(self._session, storage=self._storage).ensure_workspace(workspace_id)
        return await self._repo.list(workspace_id, enabled_only=enabled_only)

    async def backfill_missing_packages(self) -> int:
        result = await self._session.execute(
            select(WorkspaceSkill).where(WorkspaceSkill.package_object_key == "")
        )
        skills = list(result.scalars().all())
        for skill in skills:
            package = create_legacy_skill_package(
                skill.name,
                skill.description,
                skill.content,
                skill.package_files if isinstance(skill.package_files, dict) else {},
            )
            object_key = await self._upload_package(
                workspace_id=skill.workspace_id,
                skill_id=skill.id,
                package=package,
            )
            skill.package_object_key = object_key
            skill.package_filename = package.package_filename
            skill.package_size = len(package.package_bytes)
            skill.package_mime_type = "application/zip"
            skill.content_hash = package.content_hash
            if not skill.package_manifest:
                skill.package_manifest = package.manifest
            skill.package_files = {}
        await self._session.flush()
        return len(skills)

    async def save_skill(self, payload: dict[str, Any]) -> WorkspaceSkill:
        name = str(payload["name"]).strip()
        description = str(payload.get("description") or "").strip()
        content = str(payload.get("content") or "")
        package = create_manual_skill_package(name, description, content)
        existing = await self._resolve_existing(payload, name)
        self._assert_mutable(existing)
        skill_id = existing.id if existing else str(payload.get("id") or uuid4().hex[:16])
        object_key = await self._upload_package(
            workspace_id=str(payload["workspace_id"]).strip(),
            skill_id=skill_id,
            package=package,
        )
        record = {
            "id": skill_id,
            "workspace_id": str(payload["workspace_id"]).strip(),
            "name": name,
            "description": description,
            "content": content,
            "source_type": "manual",
            "source_path": "SKILL.md",
            "content_hash": package.content_hash,
            "package_manifest": package.manifest,
            "package_files": {},
            "package_object_key": object_key,
            "package_filename": package.package_filename,
            "package_size": len(package.package_bytes),
            "package_mime_type": "application/zip",
            "enabled": bool(payload.get("enabled", True)),
        }
        return await self._repo.upsert(record)

    async def import_skill(self, payload: dict[str, Any]) -> WorkspaceSkill:
        package = await WorkspaceSkillImportService().download_and_parse(payload)
        source_type = str(payload.get("source_type") or "url").strip()
        source_url = str(payload.get("source_url") or payload.get("registry_url") or "").strip()
        return await self._save_imported_package(
            payload,
            package,
            source_type=source_type,
            source_url=source_url,
        )

    async def upload_skill_package(
        self,
        *,
        workspace_id: str,
        package_bytes: bytes,
        filename: str,
        enabled: bool = True,
    ) -> WorkspaceSkill:
        package = parse_skill_package(package_bytes, filename=filename)
        payload = {"workspace_id": workspace_id, "enabled": enabled}
        return await self._save_imported_package(
            payload,
            package,
            source_type="upload",
            source_url="",
        )

    async def _save_imported_package(
        self,
        payload: dict[str, Any],
        package: ImportedSkillPackage,
        *,
        source_type: str,
        source_url: str,
    ) -> WorkspaceSkill:
        workspace_id = str(payload["workspace_id"]).strip()
        existing = await self._resolve_existing(payload, package.name)
        self._assert_mutable(existing)
        skill_id = existing.id if existing else str(payload.get("id") or uuid4().hex[:16])
        object_key = await self._upload_package(
            workspace_id=workspace_id,
            skill_id=skill_id,
            package=package,
        )
        record = {
            "id": skill_id,
            "workspace_id": workspace_id,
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
            "package_files": {},
            "package_object_key": object_key,
            "package_filename": package.package_filename,
            "package_size": len(package.package_bytes),
            "package_mime_type": "application/zip",
            "trust_status": "unverified",
            "enabled": bool(payload.get("enabled", True)),
        }
        return await self._repo.upsert(record)

    async def _resolve_existing(self, payload: dict[str, Any], name: str) -> WorkspaceSkill | None:
        workspace_id = str(payload["workspace_id"]).strip()
        if payload.get("id"):
            existing = await self._repo.get(workspace_id, str(payload["id"]))
            if existing:
                return existing
        return await self._repo.get_by_name(workspace_id, name)

    async def _upload_package(
        self,
        *,
        workspace_id: str,
        skill_id: str,
        package: ImportedSkillPackage,
    ) -> str:
        return await self._storage.upload_package(
            workspace_id=workspace_id,
            skill_id=skill_id,
            skill_name=package.name,
            content_hash=package.content_hash,
            package_bytes=package.package_bytes,
            package_filename=package.package_filename,
        )

    async def sync_skill(self, workspace_id: str, skill_id: str) -> WorkspaceSkill:
        skill = await self._repo.get(workspace_id, skill_id)
        if skill is None:
            raise ValueError("Skill 不存在")
        if skill.source_type == "builtin":
            from app.services.builtin_skill_service import BuiltinSkillService

            source = (skill.package_manifest or {}).get("source") or {}
            builtin_key = str(source.get("builtinKey") or skill.name)
            return await BuiltinSkillService(self._session, storage=self._storage).install(
                workspace_id,
                builtin_key,
                force=True,
            )
        if skill.source_type in {"manual", "upload"}:
            raise ValueError("本地创建或上传的 Skill 没有可同步来源")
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
        skill = await self._repo.get(workspace_id, skill_id)
        if skill is not None and skill.source_type == "builtin":
            raise ValueError("系统内置 Skill 不能删除，可以在工作区中停用")
        return await self._repo.delete(workspace_id, skill_id)

    @staticmethod
    def _assert_mutable(skill: WorkspaceSkill | None) -> None:
        if skill is not None and skill.source_type == "builtin":
            raise ValueError("系统内置 Skill 不能直接修改，请创建一个不同名称的工作区 Skill")

    async def delete_skill_packages(self, workspace_id: str, skill_id: str) -> int:
        return await self._storage.delete_skill_packages(workspace_id, skill_id)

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

            package = None
            if skill.package_object_key:
                package_bytes = await self._storage.download_package(skill)
                package = parse_skill_package(package_bytes, filename=skill.package_filename or "skill.zip")

            resource_path = str(payload.get("resource_path") or "").strip().replace("\\", "/")
            if resource_path:
                package_files = package.files if package else (
                    skill.package_files if isinstance(skill.package_files, dict) else {}
                )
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
            skill_content = package.content if package else skill.content
            metadata, body = parse_frontmatter(skill_content)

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
                    "resources": (
                        list((package.manifest or {}).get("files") or [])
                        if package
                        else sorted((skill.package_files or {}).keys())
                    ),
                    "packageSource": "minio" if package else "legacy_database",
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

    def build_run_tool(self, workspace_id: str, skills: list[WorkspaceSkill]) -> AgentToolDefinition | None:
        executable_skills = [skill for skill in skills if skill.enabled and get_skill_execution_config(skill)]
        if not executable_skills:
            return None
        skill_names = [skill.name for skill in executable_skills]
        input_model = create_model(
            "RunUserSkillInput",
            skill_name=(str, Field(description="Exact executable workspace skill name")),
            params=(dict[str, Any], Field(default_factory=dict, description="JSON parameters for the skill script")),
        )

        async def _executor(payload: dict[str, Any], session) -> AgentToolExecutionResult:
            requested_name = str(payload.get("skill_name") or "").strip()
            if not requested_name:
                return AgentToolExecutionResult(ok=False, summary="缺少 skill_name", errors=["skill_name is required"])
            skill = await WorkspaceSkillRepository(session).get_by_name(workspace_id, requested_name)
            if not skill or not skill.enabled:
                return AgentToolExecutionResult(
                    ok=False,
                    summary=f"Skill 不存在: {requested_name}",
                    errors=[f'skill "{requested_name}" not found'],
                )
            if not get_skill_execution_config(skill):
                return AgentToolExecutionResult(
                    ok=False,
                    summary=f"Skill 不可执行: {requested_name}",
                    errors=["Skill must declare execution.runtime and execution.entrypoint"],
                )
            result = await WorkspaceSkillRunnerService(session=session).run(skill, payload.get("params") or {})
            succeeded = result.get("status") == "succeeded"
            return AgentToolExecutionResult(
                ok=succeeded,
                summary=(f"Skill 执行完成: {skill.name}" if succeeded else f"Skill 执行失败: {skill.name}"),
                data=result,
                errors=(
                    []
                    if succeeded
                    else [str(result.get("error") or result.get("stderr") or "Skill execution failed")]
                ),
            )

        return AgentToolDefinition(
            name="run_user_skill",
            title="Run User Skill",
            description=(
                "Run an executable workspace skill in the isolated Skill Runner. "
                f"Available executable skills: {', '.join(skill_names[:50])}"
            ),
            category="skill",
            service="skill-runner",
            input_model=input_model,
            executor=_executor,
            defer_loading=True,
            execute_locally=True,
            params={"workspaceId": workspace_id, "skillNames": skill_names},
            input_schema_override=input_model.model_json_schema(),
        )
