from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from pydantic import Field, create_model
from sqlalchemy import select

from app.config import settings
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult
from app.core.file_system.service import FileService
from app.libs.logging import get_logger
from app.models.workspace_skill import WorkspaceSkill
from app.repositories.workspace_skill_repository import WorkspaceSkillRepository
from app.services.skill_run_errors import SkillRunError
from app.services.workspace_skill_import_service import (
    ImportedSkillPackage,
    WorkspaceSkillImportService,
    create_legacy_skill_package,
    create_manual_skill_package,
    parse_skill_package,
)
from app.services.workspace_skill_runner_service import WorkspaceSkillRunnerService, get_skill_execution_config
from app.services.workspace_skill_storage_service import WorkspaceSkillStorageService

logger = get_logger("services.workspace_skill")


def _canonical_skill_name(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", value.strip().lower())
    return re.sub(r"-{2,}", "-", normalized.strip("-"))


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
            "trust_status": "unverified",
            "verified_at": None,
            "verified_by": None,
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

    async def install_generated_skill_artifact(
        self,
        *,
        workspace_id: str,
        file_id: str,
        enabled: bool = True,
    ) -> WorkspaceSkill:
        """Install a ZIP produced by the verified built-in skill-creator.

        The runner remains isolated from the database and object storage. The
        trusted backend verifies the workspace-owned artifact, parses it through
        the normal import pipeline, and stores the installed package under the
        workspace Skill prefix in MinIO.
        """
        file_service = FileService(self._session)
        artifact = await file_service.get_file(file_id, workspace_id)
        if artifact is None:
            raise ValueError("Skill 创建产物不存在或不属于当前工作区")
        metadata = artifact.meta if isinstance(artifact.meta, dict) else {}
        if artifact.context != "skill_run" or metadata.get("source") != "skill_run":
            raise ValueError("只能安装 Skill Runner 生成的工作区产物")
        if metadata.get("skillName") != "skill-creator":
            raise ValueError("只能自动安装系统内置 skill-creator 生成的产物")
        if not str(artifact.name or "").lower().endswith(".zip"):
            raise ValueError("Skill 创建产物必须是 ZIP 安装包")

        package_bytes = await file_service.get_file_content(artifact, workspace_id)
        package = parse_skill_package(package_bytes, filename=artifact.name)
        package.manifest = {
            **(package.manifest or {}),
            "source": {
                "type": "generated",
                "fileId": artifact.id,
                "runId": str(metadata.get("runId") or ""),
                "creatorSkillId": str(metadata.get("skillId") or ""),
                "creatorSkillName": "skill-creator",
            },
        }
        return await self._save_imported_package(
            {"workspace_id": workspace_id, "enabled": enabled},
            package,
            source_type="generated",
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
            "verified_at": None,
            "verified_by": None,
            "enabled": bool(payload.get("enabled", True)),
        }
        return await self._repo.upsert(record)

    async def set_trust_status(
        self,
        workspace_id: str,
        skill_id: str,
        *,
        status: str,
        actor_user_id: str | None,
    ) -> WorkspaceSkill:
        skill = await self._repo.get(workspace_id, skill_id)
        if skill is None:
            raise ValueError("Skill 不存在")
        if skill.source_type == "builtin":
            raise ValueError("系统内置 Skill 的信任状态由系统维护")
        if status not in {"verified", "unverified"}:
            raise ValueError("Skill 信任状态无效")

        if status == "verified":
            execution = get_skill_execution_config(skill)
            if not execution:
                raise ValueError("该 Skill 没有可执行的 Python execution 声明，不能审核为可执行")
            if not skill.package_object_key:
                raise ValueError("该 Skill 尚未存储完整执行包")
            package_bytes = await self._storage.download_package(skill)
            package = parse_skill_package(package_bytes, filename=skill.package_filename or "skill.zip")
            entrypoint = execution["entrypoint"]
            source = package.files.get(entrypoint)
            if source is None:
                raise ValueError(f"Skill execution 入口不存在: {entrypoint}")
            if not entrypoint.lower().endswith(".py"):
                raise ValueError("Skill Runner 仅支持 Python .py 执行入口")
            try:
                compile(source, entrypoint, "exec")
            except SyntaxError as exc:
                raise ValueError(f"Skill execution 入口存在 Python 语法错误: {exc.msg}") from exc
            skill.trust_status = "verified"
            skill.verified_at = datetime.now(UTC)
            skill.verified_by = actor_user_id
        else:
            skill.trust_status = "unverified"
            skill.verified_at = None
            skill.verified_by = None
        await self._session.flush()
        return skill

    async def set_enabled(self, workspace_id: str, skill_id: str, *, enabled: bool) -> WorkspaceSkill:
        skill = await self._repo.get(workspace_id, skill_id)
        if skill is None:
            raise ValueError("Skill 不存在")
        skill.enabled = enabled
        await self._session.flush()
        return skill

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
        if skill.source_type in {"manual", "upload", "generated"}:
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
            if settings.skill_load_require_verified and skill.trust_status != "verified":
                return AgentToolExecutionResult(
                    ok=False,
                    summary=f"Skill 尚未通过信任审核，禁止加载指令: {skill.name}",
                    errors=["skill_trust_not_verified"],
                    data={"skillName": skill.name, "trustStatus": skill.trust_status},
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
        # 只允许 verified 状态的 Skill 出现在可执行列表里
        executable_skills = [
            skill
            for skill in skills
            if skill.enabled
            and skill.trust_status == "verified"
            and get_skill_execution_config(skill)
        ]
        if not executable_skills:
            return None
        skill_names = [skill.name for skill in executable_skills]
        input_model = create_model(
            "RunUserSkillInput",
            skill_name=(str, Field(description="Exact executable workspace skill name")),
            params=(dict[str, Any], Field(default_factory=dict, description="JSON parameters for the skill script")),
            install_generated_skill=(
                bool | None,
                Field(
                    default=None,
                    description=(
                        "Controls installation of a ZIP generated by the verified built-in skill-creator. "
                        "Omit it to install automatically, or set false only when the user explicitly requests "
                        "an export/download without installing. It has no effect on other skills."
                    ),
                ),
            ),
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
            is_verified_builtin_creator = (
                skill.name == "skill-creator"
                and skill.source_type == "builtin"
                and skill.trust_status == "verified"
            )
            requested_install = payload.get("install_generated_skill")
            install_generated_skill = (
                is_verified_builtin_creator if requested_install is None else bool(requested_install)
            )
            if install_generated_skill and not (
                is_verified_builtin_creator
            ):
                return AgentToolExecutionResult(
                    ok=False,
                    summary="自动安装仅支持系统内置 skill-creator",
                    errors=["install_generated_skill requires the verified built-in skill-creator"],
                )

            # 10 P0-2：失败出口带稳定原因码（data.errorCode 与 W1 工具契约同构）
            try:
                result = await WorkspaceSkillRunnerService(session=session).run(skill, payload.get("params") or {})
            except SkillRunError as exc:
                return AgentToolExecutionResult(
                    ok=False,
                    summary=exc.summary,
                    data={"skillId": skill.id, "skillName": skill.name, **exc.data()},
                    errors=[exc.code],
                )
            succeeded = result.get("status") == "succeeded"
            if succeeded and install_generated_skill:
                zip_artifacts = [
                    artifact
                    for artifact in result.get("artifacts") or []
                    if isinstance(artifact, dict)
                    and str(artifact.get("name") or "").lower().endswith(".zip")
                    and artifact.get("fileId")
                ]
                if len(zip_artifacts) != 1:
                    return AgentToolExecutionResult(
                        ok=False,
                        summary="Skill 已生成，但未能自动安装",
                        data=result,
                        errors=["skill-creator 必须返回且只能返回一个 ZIP 安装包"],
                    )
                installed = await WorkspaceSkillService(session).install_generated_skill_artifact(
                    workspace_id=workspace_id,
                    file_id=str(zip_artifacts[0]["fileId"]),
                )
                result["installedSkill"] = {
                    "id": installed.id,
                    "name": installed.name,
                    "version": installed.version,
                    "enabled": installed.enabled,
                    "sourceType": installed.source_type,
                    "trustStatus": installed.trust_status,
                    "executable": bool(get_skill_execution_config(installed)),
                    "availableFrom": (
                        "after_verification"
                        if get_skill_execution_config(installed)
                        else "instructions_only"
                    ),
                }
            return AgentToolExecutionResult(
                ok=succeeded,
                summary=(
                    (
                        f"Skill 已安装到当前工作区，待审核后可执行: {result['installedSkill']['name']}"
                        if result["installedSkill"].get("executable")
                        else f"指令型 Skill 已安装到当前工作区: {result['installedSkill']['name']}"
                    )
                    if succeeded and result.get("installedSkill")
                    else (f"Skill 执行完成: {skill.name}" if succeeded else f"Skill 执行失败: {skill.name}")
                ),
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

    def build_create_tool(self, workspace_id: str, skills: list[WorkspaceSkill]) -> AgentToolDefinition | None:
        """Build the direct super-agent entrypoint for the trusted skill creator."""
        creator = next(
            (
                skill
                for skill in skills
                if skill.name == "skill-creator"
                and skill.enabled
                and skill.source_type == "builtin"
                and skill.trust_status == "verified"
                and get_skill_execution_config(skill)
            ),
            None,
        )
        if creator is None:
            return None

        input_model = create_model(
            "CreateWorkspaceSkillInput",
            operation=(
                str,
                Field(
                    default="create",
                    description="Use create for a new Skill or update after inspecting an existing Skill.",
                ),
            ),
            name=(str, Field(description="New Skill name: lowercase letters, numbers, and hyphens only.")),
            description=(
                str,
                Field(
                    max_length=500,
                    description=(
                        "What the Skill does and which user requests should trigger it. "
                        "Keep it under 500 characters."
                    ),
                ),
            ),
            instructions=(str, Field(description="Complete Markdown instructions for the generated SKILL.md.")),
            files=(
                list[dict[str, str]],
                Field(
                    default_factory=list,
                    description="Optional text resources, scripts, or assets as path/content objects.",
                ),
            ),
            display_name=(str | None, Field(default=None, description="Optional display name.")),
            short_description=(str | None, Field(default=None, description="Optional UI short description.")),
            default_prompt=(
                str | None,
                Field(default=None, description="Optional example prompt containing $skill-name."),
            ),
            execution=(
                dict[str, Any] | None,
                Field(default=None, description="Optional Qianzhi Python execution configuration."),
            ),
            existing_skill_name=(
                str | None,
                Field(default=None, description="Required for update: the inspected existing Skill name."),
            ),
            existing_content_hash=(
                str | None,
                Field(
                    default=None,
                    description="Required for update: contentHash returned by inspect_workspace_skill.",
                ),
            ),
            iteration_notes=(
                str | None,
                Field(
                    default=None,
                    description="Observed real-use failure or requested refinement; use it to improve this revision.",
                ),
            ),
            acceptance_tests=(
                list[str],
                Field(
                    default_factory=list,
                    description=(
                        "Two or three realistic user prompts for post-install behavioral trials. "
                        "They are returned as pending trials because a newly installed Skill becomes "
                        "available to the agent registry on the next request."
                    ),
                ),
            ),
            export_only=(
                bool,
                Field(
                    default=False,
                    description="Set true only when the user explicitly requests a ZIP export without installation.",
                ),
            ),
        )

        async def _executor(payload: dict[str, Any], session) -> AgentToolExecutionResult:
            operation = str(payload.get("operation") or "create").strip().lower()
            if operation not in {"create", "update"}:
                return AgentToolExecutionResult(
                    ok=False,
                    summary="Skill 操作类型无效",
                    errors=["operation must be create or update"],
                )
            existing_name = str(payload.get("existing_skill_name") or "").strip()
            requested_name = _canonical_skill_name(str(payload.get("name") or ""))
            if not requested_name:
                return AgentToolExecutionResult(
                    ok=False,
                    summary="Skill 名称无效",
                    errors=["name must normalize to lowercase letters, numbers, and hyphens"],
                )
            if operation == "update":
                if not existing_name:
                    return AgentToolExecutionResult(
                        ok=False,
                        summary="更新 Skill 前必须先检查现有定义",
                        errors=["existing_skill_name is required for update"],
                    )
                existing = await WorkspaceSkillRepository(session).get_by_name(workspace_id, existing_name)
                if existing is None:
                    return AgentToolExecutionResult(
                        ok=False,
                        summary=f"待更新的 Skill 不存在: {existing_name}",
                        errors=[f'skill "{existing_name}" not found'],
                    )
                if existing.source_type == "builtin":
                    return AgentToolExecutionResult(
                        ok=False,
                        summary="系统内置 Skill 不可直接更新",
                        errors=["create a new Skill instead of overwriting a builtin Skill"],
                    )
                if requested_name != existing.name:
                    return AgentToolExecutionResult(
                        ok=False,
                        summary="更新 Skill 时不能更改名称",
                        errors=["name must match existing_skill_name for update"],
                    )
                inspected_hash = str(payload.get("existing_content_hash") or "").strip()
                if not inspected_hash:
                    return AgentToolExecutionResult(
                        ok=False,
                        summary="更新 Skill 前必须提供已检查版本",
                        errors=["existing_content_hash is required for update"],
                    )
                if inspected_hash != str(existing.content_hash or ""):
                    return AgentToolExecutionResult(
                        ok=False,
                        summary="Skill 已在检查后发生变化",
                        errors=["existing_content_hash does not match the current Skill version"],
                    )
            else:
                existing = await WorkspaceSkillRepository(session).get_by_name(workspace_id, requested_name)
                if existing is not None:
                    return AgentToolExecutionResult(
                        ok=False,
                        summary=f"Skill 已存在: {requested_name}",
                        errors=["use operation=update after inspect_workspace_skill instead of overwriting a Skill"],
                    )
            current_creator = await WorkspaceSkillRepository(session).get_by_name(workspace_id, "skill-creator")
            if not (
                current_creator
                and current_creator.enabled
                and current_creator.source_type == "builtin"
                and current_creator.trust_status == "verified"
                and get_skill_execution_config(current_creator)
            ):
                return AgentToolExecutionResult(
                    ok=False,
                    summary="可信的内置 skill-creator 不可用",
                    errors=["create_workspace_skill requires the verified built-in skill-creator"],
                )

            params = {
                key: value
                for key, value in payload.items()
                if key
                not in {
                    "operation",
                    "existing_skill_name",
                    "existing_content_hash",
                    "iteration_notes",
                    "acceptance_tests",
                    "export_only",
                    "exportOnly",
                }
                and value is not None
            }
            params["name"] = requested_name
            run_tool = self.build_run_tool(workspace_id, [current_creator])
            if run_tool is None:
                return AgentToolExecutionResult(
                    ok=False,
                    summary="可信的内置 skill-creator 不可执行",
                    errors=["skill-creator has no executable configuration"],
                )
            logger.info(
                "Workspace Skill %s requested: workspace=%s name=%s exportOnly=%s "
                "hasIterationNotes=%s creatorVersion=%s",
                operation,
                workspace_id,
                params.get("name"),
                bool(payload.get("export_only", False)),
                bool(str(payload.get("iteration_notes") or "").strip()),
                current_creator.version,
            )
            result = await run_tool.executor(
                {
                    "skill_name": "skill-creator",
                    "params": params,
                    "install_generated_skill": not bool(payload.get("export_only", False)),
                },
                session,
            )
            logger.info(
                "Workspace Skill %s finished: workspace=%s name=%s ok=%s installed=%s",
                operation,
                workspace_id,
                params.get("name"),
                result.ok,
                bool((result.data or {}).get("installedSkill")),
            )
            if result.ok and isinstance(result.data, dict):
                requested_tests = [
                    str(item).strip()
                    for item in (payload.get("acceptance_tests") or [])
                    if str(item).strip()
                ][:3]
                if not requested_tests:
                    default_prompt = str(payload.get("default_prompt") or "").strip()
                    requested_tests = [
                        default_prompt or f"请使用 ${requested_name} 完成一个典型任务",
                        f"根据这个需求自主选择合适的技能：{str(payload.get('description') or '').strip()}",
                    ]
                static_checks = [
                    {
                        "name": "artifact_created",
                        "passed": bool(
                            payload.get("export_only", False)
                            or result.data.get("installedSkill")
                            or result.data.get("artifacts")
                        ),
                    },
                    {
                        "name": "trigger_description_present",
                        "passed": bool(str(payload.get("description") or "").strip()),
                    },
                    {
                        "name": "instructions_present",
                        "passed": bool(str(payload.get("instructions") or "").strip()),
                    },
                ]
                result.data["acceptance"] = {
                    "staticStatus": (
                        "passed" if all(item["passed"] for item in static_checks) else "failed"
                    ),
                    "staticChecks": static_checks,
                    "behavioralStatus": (
                        "not_applicable"
                        if bool(payload.get("export_only", False))
                        else "pending_next_agent_request"
                    ),
                    "behavioralCases": requested_tests,
                }
                result.data["iteration"] = {
                    "onFailure": [
                        "inspect_workspace_skill",
                        "create_workspace_skill(operation=update, iteration_notes=<observed failure>)",
                        "retry behavioral case",
                    ],
                    "requiresObservedFailure": True,
                }
            return result

        return AgentToolDefinition(
            name="create_workspace_skill",
            title="Create Workspace Skill",
            description=(
                "Create or update an installable workspace Skill through the verified built-in skill-creator. "
                "Do not call this merely to run, test, validate, or repair an existing Skill; inspect and update "
                "that exact Skill instead, and never create a differently named substitute without an explicit "
                "request. "
                "Use a precise trigger description, reusable instructions, and scripts only for deterministic work. "
                "For updates, first call inspect_workspace_skill, then pass operation=update and existing_skill_name. "
                "Provide two or three realistic acceptance_tests. The generated Skill is installed automatically "
                "unless export_only is true; behavioral trials run from the next agent request."
            ),
            category="skill",
            service="skill-creator",
            input_model=input_model,
            executor=_executor,
            defer_loading=False,
            execute_locally=True,
            params={"workspaceId": workspace_id, "creatorSkill": "skill-creator", "direct": True},
            input_schema_override=input_model.model_json_schema(),
        )

    def build_inspect_tool(self, workspace_id: str, skills: list[WorkspaceSkill]) -> AgentToolDefinition | None:
        if not any(skill.enabled for skill in skills):
            return None

        input_model = create_model(
            "InspectWorkspaceSkillInput",
            skill_name=(str, Field(description="Exact existing workspace Skill name to inspect before updating.")),
        )

        async def _executor(payload: dict[str, Any], session) -> AgentToolExecutionResult:
            skill_name = str(payload.get("skill_name") or "").strip()
            skill = await WorkspaceSkillRepository(session).get_by_name(workspace_id, skill_name)
            if skill is None or not skill.enabled:
                return AgentToolExecutionResult(
                    ok=False,
                    summary=f"Skill 不存在或未启用: {skill_name}",
                    errors=[f'skill "{skill_name}" not found or disabled'],
                )
            if settings.skill_load_require_verified and skill.trust_status != "verified":
                return AgentToolExecutionResult(
                    ok=False,
                    summary=f"Skill 尚未通过信任审核，禁止查看指令与源码: {skill.name}",
                    errors=["skill_trust_not_verified"],
                    data={"skillName": skill.name, "trustStatus": skill.trust_status},
                )
            package = None
            if skill.package_object_key:
                package_bytes = await self._storage.download_package(skill)
                package = parse_skill_package(package_bytes, filename=skill.package_filename or "skill.zip")
            return AgentToolExecutionResult(
                ok=True,
                summary=f"已检查 Skill: {skill.name}",
                data={
                    "name": skill.name,
                    "description": skill.description,
                    "version": skill.version,
                    "contentHash": skill.content_hash,
                    "sourceType": skill.source_type,
                    "instructions": package.content if package else skill.content,
                    "files": package.files if package else (skill.package_files or {}),
                    "manifest": package.manifest if package else skill.package_manifest,
                },
            )

        return AgentToolDefinition(
            name="inspect_workspace_skill",
            title="Inspect Workspace Skill",
            description="Inspect an existing Skill and its text resources before creating an update.",
            category="skill",
            service="skill-creator",
            input_model=input_model,
            executor=_executor,
            defer_loading=False,
            execute_locally=True,
            params={"workspaceId": workspace_id, "direct": True},
            input_schema_override=input_model.model_json_schema(),
        )
