from __future__ import annotations

import base64
import binascii
import hashlib
import json
import mimetypes
from pathlib import PurePosixPath
from typing import Any
from uuid import uuid4

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.file_system.service import FileService
from app.models.workspace_skill import WorkspaceSkill
from app.services.workspace_skill_storage_service import WorkspaceSkillStorageService


class SkillRunnerError(RuntimeError):
    pass


def get_skill_execution_config(skill: WorkspaceSkill) -> dict[str, Any] | None:
    manifest = skill.package_manifest if isinstance(skill.package_manifest, dict) else {}
    metadata = manifest.get("metadata") if isinstance(manifest.get("metadata"), dict) else {}
    execution = metadata.get("execution") if isinstance(metadata.get("execution"), dict) else None
    if not execution:
        return None
    runtime = str(execution.get("runtime") or "").strip().lower()
    entrypoint = str(execution.get("entrypoint") or "").strip().replace("\\", "/")
    if runtime != "python" or not entrypoint:
        return None
    try:
        declared_timeout = int(execution.get("timeoutSeconds") or execution.get("timeout_seconds") or 60)
    except (TypeError, ValueError):
        declared_timeout = 60
    return {
        "runtime": runtime,
        "entrypoint": entrypoint,
        "timeoutSeconds": max(1, min(declared_timeout, settings.skill_runner_max_timeout_seconds)),
    }


class WorkspaceSkillRunnerService:
    def __init__(
        self,
        *,
        session: AsyncSession | None = None,
        package_storage: WorkspaceSkillStorageService | None = None,
        file_service: FileService | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._package_storage = package_storage or WorkspaceSkillStorageService()
        self._file_service = file_service or (FileService(session) if session is not None else None)
        self._client = client

    async def run(self, skill: WorkspaceSkill, parameters: dict[str, Any]) -> dict[str, Any]:
        if not settings.skill_runner_enabled:
            raise SkillRunnerError("Skill Runner 未启用")
        
        # 信任门禁：只允许 verified 状态的 Skill 执行
        if skill.trust_status != "verified":
            raise SkillRunnerError(
                f"该 Skill 未经验证，不能执行 (当前状态: {skill.trust_status})"
            )
        
        execution = get_skill_execution_config(skill)
        if not execution:
            raise SkillRunnerError("该 Skill 没有可执行的 execution 声明")
        if not skill.package_object_key:
            raise SkillRunnerError("该 Skill 尚未存储完整执行包")

        package = await self._package_storage.download_package(skill)
        if len(package) > settings.skill_runner_max_package_bytes:
            raise SkillRunnerError("Skill 包超过执行大小限制")
        package_sha256 = hashlib.sha256(package).hexdigest()
        if skill.content_hash and package_sha256 != skill.content_hash:
            raise SkillRunnerError("Skill 包哈希校验失败")

        run_id = uuid4().hex
        if len(json.dumps(parameters, ensure_ascii=False).encode("utf-8")) > settings.skill_runner_max_input_bytes:
            raise SkillRunnerError("Skill 执行参数超过大小限制")
        payload = {
            "runId": run_id,
            "workspaceId": skill.workspace_id,
            "skillId": skill.id,
            "skillName": skill.name,
            "packageSha256": package_sha256,
            "packageBase64": base64.b64encode(package).decode("ascii"),
            "runtime": execution["runtime"],
            "entrypoint": execution["entrypoint"],
            "parameters": parameters,
            "timeoutSeconds": execution["timeoutSeconds"],
        }
        response_payload = await self._call_runner(payload)
        artifacts = await self._persist_artifacts(
            workspace_id=skill.workspace_id,
            skill_id=skill.id,
            skill_name=skill.name,
            run_id=run_id,
            artifacts=response_payload.get("artifacts"),
        )
        return {
            "runId": run_id,
            "skillId": skill.id,
            "skillName": skill.name,
            "status": response_payload.get("status"),
            "exitCode": response_payload.get("exitCode"),
            "durationMs": response_payload.get("durationMs"),
            "stdout": str(response_payload.get("stdout") or ""),
            "stderr": str(response_payload.get("stderr") or ""),
            "error": str(response_payload.get("error") or ""),
            "artifacts": artifacts,
        }

    async def _call_runner(self, payload: dict[str, Any]) -> dict[str, Any]:
        timeout_seconds = float(payload["timeoutSeconds"]) + settings.skill_runner_response_grace_seconds
        client = self._client or httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds, connect=settings.skill_runner_connect_timeout_seconds),
            trust_env=False,
        )
        owns_client = self._client is None
        try:
            response = await client.post(
                f"{settings.skill_runner_endpoint.rstrip('/')}/v1/runs",
                headers={"Authorization": f"Bearer {settings.skill_runner_internal_token}"},
                json=payload,
            )
            response.raise_for_status()
            loaded = response.json()
            if not isinstance(loaded, dict):
                raise SkillRunnerError("Skill Runner 返回了无效响应")
            if loaded.get("runId") != payload["runId"]:
                raise SkillRunnerError("Skill Runner 返回的 runId 不匹配")
            if loaded.get("status") not in {"succeeded", "failed"}:
                raise SkillRunnerError("Skill Runner 返回了未知状态")
            return loaded
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:500]
            raise SkillRunnerError(f"Skill Runner 请求失败: HTTP {exc.response.status_code} {detail}") from exc
        except httpx.RequestError as exc:
            raise SkillRunnerError(f"无法连接 Skill Runner: {exc}") from exc
        finally:
            if owns_client:
                await client.aclose()

    async def _persist_artifacts(
        self,
        *,
        workspace_id: str,
        skill_id: str,
        skill_name: str,
        run_id: str,
        artifacts: object,
    ) -> list[dict[str, Any]]:
        if self._file_service is None:
            raise SkillRunnerError("Skill 产物持久化需要数据库会话")
        if not isinstance(artifacts, list):
            raise SkillRunnerError("Skill Runner 产物列表格式错误")
        if len(artifacts) > settings.skill_runner_max_output_files:
            raise SkillRunnerError("Skill Runner 返回的产物数量超过限制")

        validated: list[tuple[str, str, bytes, str]] = []
        total_size = 0
        for item in artifacts:
            if not isinstance(item, dict):
                raise SkillRunnerError("Skill Runner 产物格式错误")
            raw_path = str(item.get("path") or "")
            path = PurePosixPath(raw_path)
            if (
                not raw_path
                or len(raw_path) > 1000
                or "\\" in raw_path
                or "\x00" in raw_path
                or any(ord(character) < 0x20 for character in raw_path)
                or path.is_absolute()
                or any(part in {"", ".", ".."} for part in path.parts)
            ):
                raise SkillRunnerError("Skill Runner 返回了不安全的产物路径")
            try:
                content = base64.b64decode(str(item.get("contentBase64") or ""), validate=True)
            except (binascii.Error, ValueError) as exc:
                raise SkillRunnerError(f"产物不是有效 Base64: {raw_path}") from exc
            if len(content) > settings.skill_runner_max_artifact_bytes:
                raise SkillRunnerError(f"产物超过单文件限制: {raw_path}")
            total_size += len(content)
            if total_size > settings.skill_runner_max_total_artifact_bytes:
                raise SkillRunnerError("产物总大小超过限制")
            digest = hashlib.sha256(content).hexdigest()
            if digest != str(item.get("sha256") or "") or len(content) != int(item.get("size") or -1):
                raise SkillRunnerError(f"产物完整性校验失败: {raw_path}")
            mime_type = str(item.get("mimeType") or "").strip()
            validated.append((raw_path, mime_type, content, digest))

        registered_file_ids: list[str] = []
        result: list[dict[str, Any]] = []
        try:
            for raw_path, declared_mime, content, digest in validated:
                filename = PurePosixPath(raw_path).name
                mime_type = mimetypes.guess_type(filename)[0] or declared_mime or "application/octet-stream"
                stored = await self._file_service.create_file(
                    workspace_id=workspace_id,
                    name=filename,
                    content=content,
                    mime_type=mime_type,
                    context="skill_run",
                    resource_scope="team",
                    metadata={
                        "source": "skill_run",
                        "runId": run_id,
                        "skillId": skill_id,
                        "skillName": skill_name,
                        "artifactPath": raw_path,
                        "sha256": digest,
                    },
                )
                file_id = str(stored["id"])
                object_key = str(stored["key"])
                registered_file_ids.append(file_id)
                result.append(
                    {
                        "fileId": file_id,
                        "name": filename,
                        "path": raw_path,
                        "objectKey": object_key,
                        "downloadUrl": f"/api/v1/files/workspace/{file_id}/download",
                        "mimeType": mime_type,
                        "size": len(content),
                        "sha256": digest,
                    }
                )
        except Exception:
            for file_id in registered_file_ids:
                try:
                    await self._file_service.permanent_delete_file(file_id, workspace_id)
                except Exception:
                    pass
            raise
        return result
