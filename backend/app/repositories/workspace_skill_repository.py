from __future__ import annotations

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.workspace_skill import WorkspaceSkill


class WorkspaceSkillRepository:
    _schema_checked = False

    def __init__(self, session: AsyncSession):
        self._session = session

    async def _ensure_schema(self) -> None:
        if WorkspaceSkillRepository._schema_checked:
            return
        await self._session.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS workspace_skills (
                    id VARCHAR(64) PRIMARY KEY,
                    workspace_id VARCHAR(64) NOT NULL,
                    name VARCHAR(128) NOT NULL,
                    description VARCHAR(500) NOT NULL DEFAULT '',
                    content TEXT NOT NULL DEFAULT '',
                    source_type VARCHAR(32) NOT NULL DEFAULT 'manual',
                    source_url VARCHAR(2000) NOT NULL DEFAULT '',
                    source_ref VARCHAR(255) NOT NULL DEFAULT '',
                    source_path VARCHAR(1000) NOT NULL DEFAULT '',
                    version VARCHAR(64) NOT NULL DEFAULT '',
                    content_hash VARCHAR(64) NOT NULL DEFAULT '',
                    package_manifest JSONB NOT NULL DEFAULT '{}'::jsonb,
                    package_files JSONB NOT NULL DEFAULT '{}'::jsonb,
                    trust_status VARCHAR(32) NOT NULL DEFAULT 'unverified',
                    enabled BOOLEAN NOT NULL DEFAULT true,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
        )
        for column_ddl in (
            "ADD COLUMN IF NOT EXISTS source_type VARCHAR(32) NOT NULL DEFAULT 'manual'",
            "ADD COLUMN IF NOT EXISTS source_url VARCHAR(2000) NOT NULL DEFAULT ''",
            "ADD COLUMN IF NOT EXISTS source_ref VARCHAR(255) NOT NULL DEFAULT ''",
            "ADD COLUMN IF NOT EXISTS source_path VARCHAR(1000) NOT NULL DEFAULT ''",
            "ADD COLUMN IF NOT EXISTS version VARCHAR(64) NOT NULL DEFAULT ''",
            "ADD COLUMN IF NOT EXISTS content_hash VARCHAR(64) NOT NULL DEFAULT ''",
            "ADD COLUMN IF NOT EXISTS package_manifest JSONB NOT NULL DEFAULT '{}'::jsonb",
            "ADD COLUMN IF NOT EXISTS package_files JSONB NOT NULL DEFAULT '{}'::jsonb",
            "ADD COLUMN IF NOT EXISTS trust_status VARCHAR(32) NOT NULL DEFAULT 'unverified'",
        ):
            await self._session.execute(text(f"ALTER TABLE workspace_skills {column_ddl}"))
        await self._session.execute(
            text(
                """
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_constraint
                        WHERE conname = 'uq_workspace_skills_workspace_name'
                    ) THEN
                        ALTER TABLE workspace_skills
                        ADD CONSTRAINT uq_workspace_skills_workspace_name UNIQUE (workspace_id, name);
                    END IF;
                END $$;
                """
            )
        )
        await self._session.execute(
            text("CREATE INDEX IF NOT EXISTS idx_workspace_skills_workspace_id ON workspace_skills(workspace_id)")
        )
        await self._session.execute(
            text("CREATE INDEX IF NOT EXISTS idx_workspace_skills_enabled ON workspace_skills(workspace_id, enabled)")
        )
        WorkspaceSkillRepository._schema_checked = True

    async def list(self, workspace_id: str, enabled_only: bool = False) -> list[WorkspaceSkill]:
        await self._ensure_schema()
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
        await self._ensure_schema()
        result = await self._session.execute(
            select(WorkspaceSkill).where(
                WorkspaceSkill.workspace_id == workspace_id,
                WorkspaceSkill.id == skill_id,
            )
        )
        return result.scalars().first()

    async def get_by_name(self, workspace_id: str, name: str) -> WorkspaceSkill | None:
        await self._ensure_schema()
        result = await self._session.execute(
            select(WorkspaceSkill).where(
                WorkspaceSkill.workspace_id == workspace_id,
                WorkspaceSkill.name == name,
            )
        )
        return result.scalars().first()

    async def upsert(self, payload: dict) -> WorkspaceSkill:
        await self._ensure_schema()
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
            row.trust_status = payload.get("trust_status", row.trust_status)
            row.enabled = payload.get("enabled", row.enabled)
        else:
            row = WorkspaceSkill(**payload)
            self._session.add(row)
        await self._session.flush()
        return row

    async def delete(self, workspace_id: str, skill_id: str) -> bool:
        await self._ensure_schema()
        result = await self._session.execute(
            delete(WorkspaceSkill).where(
                WorkspaceSkill.workspace_id == workspace_id,
                WorkspaceSkill.id == skill_id,
            )
        )
        await self._session.flush()
        return (result.rowcount or 0) > 0
