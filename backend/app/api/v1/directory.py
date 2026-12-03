"""企业组织目录 API（模块 01 §9 · 01/FR-V2-3，v2.9.5）。

- GET  /directory/tree：目录树快照（Casdoor 消费，TTL 缓存 + 陈旧降级标注）
- POST /directory/refresh：强制刷新（automation.write）
- GET  /directory/binding：本工作区的组织绑定
- PUT  /directory/binding：绑定/换绑组织（automation.write + 审计）
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    require_csrf_token,
    require_workspace_capability,
)
from app.config import settings
from app.db.session_factory import session_factory
from app.models.workspace_directory_binding import WorkspaceDirectoryBinding
from app.services.casdoor_directory_service import CasdoorDirectoryService

router = APIRouter(dependencies=[Depends(current_workspace_context)])

_directory_service = CasdoorDirectoryService()


class BindingBody(BaseModel):
    casdoor_org_name: str = Field(min_length=1, max_length=120)


async def _get_binding(workspace_id: str) -> WorkspaceDirectoryBinding | None:
    async with session_factory.create_session() as session:
        from sqlalchemy import select

        return (
            await session.execute(
                select(WorkspaceDirectoryBinding).where(
                    WorkspaceDirectoryBinding.workspace_id == workspace_id
                )
            )
        ).scalar_one_or_none()


@router.get("/tree", dependencies=[Depends(require_workspace_capability("automation.read"))])
async def get_directory_tree(force_refresh: bool = Query(False)):
    """目录树快照（缓存 TTL 内直接回缓存；Casdoor 不可达按陈旧缓存降级）。"""
    binding = await _get_binding(current_workspace_id())
    org = binding.casdoor_org_name if binding else ""
    if not binding or not binding.enabled:
        return {"enabled": False, "reason": "workspace_not_bound", "groups": []}
    return await _directory_service.get_directory_tree(org, force_refresh=force_refresh)


@router.post(
    "/refresh",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def refresh_directory():
    binding = await _get_binding(current_workspace_id())
    if not binding or not binding.enabled:
        raise HTTPException(status_code=404, detail="工作区未绑定组织目录")
    return await _directory_service.get_directory_tree(
        binding.casdoor_org_name, force_refresh=True
    )


@router.get("/binding", dependencies=[Depends(require_workspace_capability("automation.read"))])
async def get_binding():
    binding = await _get_binding(current_workspace_id())
    if binding is None:
        return {"bound": False}
    return {
        "bound": True,
        "casdoorOrgName": binding.casdoor_org_name,
        "enabled": binding.enabled,
    }


@router.put(
    "/binding",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def set_binding(
    body: BindingBody, context: WorkspaceContext = Depends(current_workspace_context)
):
    """绑定/换绑组织目录（存量工作区可挂入；换绑留审计）。"""
    if not settings.casdoor_origin or not settings.casdoor_admin_username:
        raise HTTPException(
            status_code=409,
            detail={"code": "casdoor_admin_not_configured", "message": "目录源未配置（Casdoor Admin）"},
        )
    workspace_id = current_workspace_id()
    actor_id = context.user.id if context.user else None
    async with session_factory.create_session() as session:
        from sqlalchemy import select

        binding = (
            await session.execute(
                select(WorkspaceDirectoryBinding).where(
                    WorkspaceDirectoryBinding.workspace_id == workspace_id
                )
            )
        ).scalar_one_or_none()
        if binding is None:
            binding = WorkspaceDirectoryBinding(
                id=__import__("uuid").uuid4().hex[:16],
                workspace_id=workspace_id,
                casdoor_org_name=body.casdoor_org_name,
                enabled=True,
                created_by=actor_id,
            )
            session.add(binding)
            action = "directory.bound"
        else:
            binding.casdoor_org_name = body.casdoor_org_name
            binding.enabled = True
            action = "directory.rebound"
        await session.commit()
        await session.refresh(binding)
        try:
            from app.services.identity_service import append_audit_log

            await append_audit_log(
                session,
                workspace_id=workspace_id,
                actor_id=actor_id,
                action=action,
                resource_type="workspace_directory_binding",
                resource_id=binding.id,
                metadata={"casdoor_org": binding.casdoor_org_name},
            )
            await session.commit()
        except Exception:
            pass
    return {"bound": True, "casdoorOrgName": binding.casdoor_org_name}
