from __future__ import annotations

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.dynamic_tool import DynamicTool


class DynamicToolRepository:
    _schema_checked = False

    def __init__(self, session: AsyncSession):
        self._session = session

    async def _ensure_schema(self) -> None:
        if DynamicToolRepository._schema_checked:
            return
        await self._session.execute(text("ALTER TABLE dynamic_tools ALTER COLUMN id TYPE VARCHAR(64)"))
        DynamicToolRepository._schema_checked = True

    async def list(self, workspace_id: str, enabled_only: bool = False) -> list[DynamicTool]:
        stmt = select(DynamicTool).where(DynamicTool.workspace_id == workspace_id).order_by(DynamicTool.updated_at.desc())
        if enabled_only:
            stmt = stmt.where(DynamicTool.enabled.is_(True))
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_name(self, name: str, workspace_id: str) -> DynamicTool | None:
        result = await self._session.execute(
            select(DynamicTool).where(
                DynamicTool.name == name,
                DynamicTool.workspace_id == workspace_id,
            )
        )
        return result.scalars().first()

    async def upsert(self, payload: dict) -> DynamicTool:
        await self._ensure_schema()
        workspace_id = str(payload["workspace_id"])
        existing = await self.get_by_name(str(payload["name"]), workspace_id)
        if existing:
            existing.workspace_id = payload.get("workspace_id", existing.workspace_id)
            existing.title = payload.get("title", existing.title)
            existing.description = payload.get("description", existing.description)
            existing.category = payload.get("category", existing.category)
            existing.service = payload.get("service", existing.service)
            existing.tool_type = payload.get("tool_type", existing.tool_type)
            existing.input_schema = payload.get("input_schema", existing.input_schema)
            existing.config = payload.get("config", existing.config)
            existing.auth_config = payload.get("auth_config", existing.auth_config)
            existing.enabled = payload.get("enabled", existing.enabled)
            existing.exposed = payload.get("exposed", existing.exposed)
            row = existing
        else:
            row = DynamicTool(**payload)
            self._session.add(row)
        await self._session.flush()
        return row

    async def delete_by_name(self, name: str, workspace_id: str) -> bool:
        row = await self.get_by_name(name, workspace_id)
        if not row:
            return False
        await self._session.execute(
            delete(DynamicTool).where(
                DynamicTool.name == name,
                DynamicTool.workspace_id == workspace_id,
            )
        )
        await self._session.flush()
        return True
