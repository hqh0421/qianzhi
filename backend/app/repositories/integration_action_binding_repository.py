from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.integration_action_binding import IntegrationActionBinding
from app.models.integration_connection import IntegrationConnection


class IntegrationActionBindingRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def list_for_user(self, workspace_id: str, owner_user_id: str) -> list[IntegrationActionBinding]:
        result = await self._session.execute(
            select(IntegrationActionBinding)
            .where(
                IntegrationActionBinding.workspace_id == workspace_id,
                or_(
                    IntegrationActionBinding.owner_user_id == owner_user_id,
                    IntegrationActionBinding.owner_user_id.is_(None),
                ),
            )
            .order_by(IntegrationActionBinding.updated_at.desc())
        )
        return list(result.scalars().all())

    async def list_active_for_user(self, workspace_id: str, owner_user_id: str) -> list[IntegrationActionBinding]:
        """Return bindings whose owning connection is still usable."""
        result = await self._session.execute(
            select(IntegrationActionBinding)
            .join(
                IntegrationConnection,
                IntegrationConnection.id == IntegrationActionBinding.connection_id,
            )
            .where(
                IntegrationActionBinding.workspace_id == workspace_id,
                or_(
                    IntegrationActionBinding.owner_user_id == owner_user_id,
                    IntegrationActionBinding.owner_user_id.is_(None),
                ),
                IntegrationConnection.workspace_id == workspace_id,
                IntegrationConnection.status == "active",
                or_(
                    IntegrationConnection.owner_user_id == owner_user_id,
                    IntegrationConnection.owner_user_id.is_(None),
                ),
            )
            .order_by(IntegrationActionBinding.updated_at.desc())
        )
        return list(result.scalars().all())

    async def get(self, connection_id: str, action_id: str) -> IntegrationActionBinding | None:
        result = await self._session.execute(
            select(IntegrationActionBinding).where(
                IntegrationActionBinding.connection_id == connection_id,
                IntegrationActionBinding.action_id == action_id,
            )
        )
        return result.scalar_one_or_none()

    async def upsert(self, payload: dict) -> IntegrationActionBinding:
        row = await self.get(str(payload["connection_id"]), str(payload["action_id"]))
        if row is None:
            row = IntegrationActionBinding(**payload)
            self._session.add(row)
        else:
            row.enabled = payload["enabled"]
            row.exposed = payload["exposed"]
            row.approval_mode = payload["approval_mode"]
        await self._session.flush()
        return row
