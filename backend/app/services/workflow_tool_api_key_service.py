from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.workflow_tool import WorkflowTool
from app.models.workflow_tool_api_key import WorkflowToolApiKey


class WorkflowToolApiKeyService:
    def __init__(self, session: AsyncSession):
        self._session = session

    @staticmethod
    def _hash(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    async def create(
        self, *, workspace_id: str, workflow_tool_id: str, name: str, actor_user_id: str | None
    ) -> tuple[WorkflowToolApiKey, str]:
        raw = f"qz_wf_{secrets.token_urlsafe(32)}"
        row = WorkflowToolApiKey(
            id=f"wftk_{uuid.uuid4().hex}",
            workspace_id=workspace_id,
            workflow_tool_id=workflow_tool_id,
            name=name.strip(),
            key_prefix=raw[:14],
            key_hash=self._hash(raw),
            created_by=actor_user_id,
        )
        self._session.add(row)
        await self._session.flush()
        return row, raw

    async def list(self, workspace_id: str, workflow_tool_id: str) -> list[WorkflowToolApiKey]:
        result = await self._session.execute(
            select(WorkflowToolApiKey)
            .where(
                WorkflowToolApiKey.workspace_id == workspace_id,
                WorkflowToolApiKey.workflow_tool_id == workflow_tool_id,
            )
            .order_by(WorkflowToolApiKey.created_at.desc())
        )
        return list(result.scalars().all())

    async def revoke(self, workspace_id: str, workflow_tool_id: str, key_id: str) -> bool:
        row = await self._session.scalar(
            select(WorkflowToolApiKey).where(
                WorkflowToolApiKey.id == key_id,
                WorkflowToolApiKey.workspace_id == workspace_id,
                WorkflowToolApiKey.workflow_tool_id == workflow_tool_id,
            )
        )
        if row is None:
            return False
        row.enabled = False
        await self._session.flush()
        return True

    async def resolve(self, raw_key: str, workflow_tool_id: str) -> tuple[WorkflowToolApiKey, WorkflowTool] | None:
        digest = self._hash(raw_key)
        result = await self._session.execute(
            select(WorkflowToolApiKey, WorkflowTool)
            .join(WorkflowTool, WorkflowTool.id == WorkflowToolApiKey.workflow_tool_id)
            .where(
                WorkflowTool.id == workflow_tool_id,
                WorkflowToolApiKey.enabled.is_(True),
                WorkflowTool.enabled.is_(True),
                WorkflowTool.api_enabled.is_(True),
            )
        )
        for api_key, tool in result.all():
            if hmac.compare_digest(api_key.key_hash, digest):
                api_key.last_used_at = datetime.now(UTC)
                await self._session.flush()
                return api_key, tool
        return None
