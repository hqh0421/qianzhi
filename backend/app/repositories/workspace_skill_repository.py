from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.workspace_skill import WorkspaceSkill


class WorkspaceSkillRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def list(self, workspace_id: str, enabled_only: bool = False) -> list[WorkspaceSkill]:
        stmt = (
            select(WorkspaceSkill)
            .where(WorkspaceSkill.workspace_id == workspace_id)
            .order_by(WorkspaceSkill.updated_at.desc())
        )
        if enabled_only:
            stmt = stmt.where(WorkspaceSkill.enabled.is_(True))
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get(self, workspace_id: str, skill_id: str) -> WorkspaceSkill | None:
        result = await self._session.execute(
            select(WorkspaceSkill).where(
                WorkspaceSkill.workspace_id == workspace_id,
                WorkspaceSkill.id == skill_id,
            )
        )
        return result.scalars().first()

    async def get_by_name(self, workspace_id: str, name: str) -> WorkspaceSkill | None:
        result = await self._session.execute(
            select(WorkspaceSkill).where(
                WorkspaceSkill.workspace_id == workspace_id,
                WorkspaceSkill.name == name,
            )
        )
        return result.scalars().first()

    async def upsert(self, payload: dict) -> WorkspaceSkill:
        row = None
        if payload.get("id"):
            row = await self.get(str(payload["workspace_id"]), str(payload["id"]))
        if row is None:
            row = await self.get_by_name(str(payload["workspace_id"]), str(payload["name"]))
        if row:
            row.name = payload.get("name", row.name)
            row.description = payload.get("description", row.description)
            row.content = payload.get("content", row.content)
            row.source_type = payload.get("source_type", row.source_type)
            row.source_url = payload.get("source_url", row.source_url)
            row.source_ref = payload.get("source_ref", row.source_ref)
            row.source_path = payload.get("source_path", row.source_path)
            row.version = payload.get("version", row.version)
            row.content_hash = payload.get("content_hash", row.content_hash)
            row.package_manifest = payload.get("package_manifest", row.package_manifest)
            row.package_files = payload.get("package_files", row.package_files)
            row.package_object_key = payload.get("package_object_key", row.package_object_key)
            row.package_filename = payload.get("package_filename", row.package_filename)
            row.package_size = payload.get("package_size", row.package_size)
            row.package_mime_type = payload.get("package_mime_type", row.package_mime_type)
            row.trust_status = payload.get("trust_status", row.trust_status)
            if "verified_at" in payload:
                row.verified_at = payload["verified_at"]
            if "verified_by" in payload:
                row.verified_by = payload["verified_by"]
            row.enabled = payload.get("enabled", row.enabled)
        else:
            row = WorkspaceSkill(**payload)
            self._session.add(row)
        await self._session.flush()
        return row

    async def delete(self, workspace_id: str, skill_id: str) -> bool:
        result = await self._session.execute(
            delete(WorkspaceSkill).where(
                WorkspaceSkill.workspace_id == workspace_id,
                WorkspaceSkill.id == skill_id,
            )
        )
        await self._session.flush()
        return (result.rowcount or 0) > 0
