from datetime import datetime

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.integration_connection import IntegrationConnection, IntegrationCredential
from app.models.integration_oauth_state import IntegrationOAuthState


class IntegrationOAuthRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def create_state(self, payload: dict) -> IntegrationOAuthState:
        row = IntegrationOAuthState(**payload)
        self._session.add(row)
        await self._session.flush()
        return row

    async def consume_state(self, state_hash: str, now: datetime) -> IntegrationOAuthState | None:
        result = await self._session.execute(
            select(IntegrationOAuthState)
            .where(
                IntegrationOAuthState.state_hash == state_hash,
                IntegrationOAuthState.used_at.is_(None),
                IntegrationOAuthState.expires_at > now,
            )
            .with_for_update()
        )
        row = result.scalar_one_or_none()
        if row is not None:
            row.used_at = now
            await self._session.flush()
        return row

    async def create_connection(self, payload: dict) -> IntegrationConnection:
        row = IntegrationConnection(**payload)
        self._session.add(row)
        await self._session.flush()
        return row

    async def create_credential(self, payload: dict) -> IntegrationCredential:
        row = IntegrationCredential(**payload)
        self._session.add(row)
        await self._session.flush()
        return row

    async def list_connections_for_user(self, workspace_id: str, user_id: str) -> list[IntegrationConnection]:
        result = await self._session.execute(
            select(IntegrationConnection)
            .where(
                IntegrationConnection.workspace_id == workspace_id,
                or_(
                    IntegrationConnection.owner_user_id == user_id,
                    IntegrationConnection.owner_user_id.is_(None),
                ),
            )
            .order_by(IntegrationConnection.updated_at.desc())
        )
        return list(result.scalars().all())

    async def get_connection_for_user(
        self,
        workspace_id: str,
        user_id: str,
        connection_id: str,
    ) -> IntegrationConnection | None:
        result = await self._session.execute(
            select(IntegrationConnection).where(
                IntegrationConnection.id == connection_id,
                IntegrationConnection.workspace_id == workspace_id,
                or_(
                    IntegrationConnection.owner_user_id == user_id,
                    IntegrationConnection.owner_user_id.is_(None),
                ),
            )
        )
        return result.scalar_one_or_none()

    async def get_connection(
        self,
        workspace_id: str,
        connection_id: str,
    ) -> IntegrationConnection | None:
        result = await self._session.execute(
            select(IntegrationConnection).where(
                IntegrationConnection.id == connection_id,
                IntegrationConnection.workspace_id == workspace_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_workspace_app_connection(
        self,
        workspace_id: str,
        provider: str,
    ) -> IntegrationConnection | None:
        result = await self._session.execute(
            select(IntegrationConnection)
            .where(
                IntegrationConnection.workspace_id == workspace_id,
                IntegrationConnection.provider == provider,
                IntegrationConnection.auth_mode == "workspace_app",
                IntegrationConnection.owner_user_id.is_(None),
            )
            .order_by(IntegrationConnection.updated_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_credential(self, connection_id: str) -> IntegrationCredential | None:
        result = await self._session.execute(
            select(IntegrationCredential).where(IntegrationCredential.connection_id == connection_id)
        )
        return result.scalar_one_or_none()

    async def get_credential_for_update(self, connection_id: str) -> IntegrationCredential | None:
        result = await self._session.execute(
            select(IntegrationCredential).where(IntegrationCredential.connection_id == connection_id).with_for_update()
        )
        return result.scalar_one_or_none()

    async def update_credential(
        self, credential: IntegrationCredential, payload: str, refresh_after: datetime | None
    ) -> None:
        credential.secret_payload = payload
        credential.refresh_after = refresh_after
        await self._session.flush()

    async def delete_connection(self, connection_id: str) -> bool:
        result = await self._session.execute(
            delete(IntegrationConnection).where(IntegrationConnection.id == connection_id)
        )
        await self._session.flush()
        return (result.rowcount or 0) > 0
