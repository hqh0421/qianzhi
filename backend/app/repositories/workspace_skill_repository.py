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
                    enabled BOOLEAN NOT NULL DEFAULT true,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
        )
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
