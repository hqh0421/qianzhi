from __future__ import annotations

import asyncio
import hashlib

from app.models.workspace_skill import WorkspaceSkill
from app.services.object_storage_service import (
    ObjectStorageService,
    build_workspace_object_prefix,
    object_belongs_to_workspace,
)

SKILL_STORAGE_CATEGORY = "skills"


class WorkspaceSkillStorageService:
    """Persist complete Skill bundles under a workspace-scoped MinIO prefix."""

    def __init__(self, storage: ObjectStorageService | None = None) -> None:
        self._storage = storage or ObjectStorageService()

    async def upload_package(
        self,
        *,
        workspace_id: str,
        skill_id: str,
        skill_name: str,
        content_hash: str,
        package_bytes: bytes,
        package_filename: str,
    ) -> str:
        filename = package_filename or f"{skill_name}.zip"
        return await self._storage.upload_workspace_bytes(
            workspace_id=workspace_id,
            category=SKILL_STORAGE_CATEGORY,
            subfolder=skill_id,
            object_id=(content_hash or "package")[:16],
            file_name=filename,
            data=package_bytes,
            content_type="application/zip",
        )

    async def download_package(self, skill: WorkspaceSkill) -> bytes:
        object_name = str(skill.package_object_key or "")
        expected_prefix = (
            f"{build_workspace_object_prefix(skill.workspace_id, SKILL_STORAGE_CATEGORY)}{skill.id}/"
        )
        belongs_to_workspace = object_belongs_to_workspace(object_name, skill.workspace_id)
        if not belongs_to_workspace or not object_name.startswith(expected_prefix):
            raise ValueError("Skill 包对象不属于当前工作区或 Skill")
        data, _ = await self._storage.download_bytes(object_name)
        if skill.content_hash and hashlib.sha256(data).hexdigest() != skill.content_hash:
            raise ValueError("Skill 包内容哈希校验失败")
        return data

    async def delete_skill_packages(self, workspace_id: str, skill_id: str) -> int:
        prefix = f"{build_workspace_object_prefix(workspace_id, SKILL_STORAGE_CATEGORY)}{skill_id}/"
        objects = await asyncio.to_thread(
            lambda: list(
                self._storage.client.list_objects(
                    self._storage.bucket,
                    prefix=prefix,
                    recursive=True,
                )
            )
        )
        count = 0
        for item in objects:
            await self._storage.delete_object(item.object_name)
            count += 1
        return count
