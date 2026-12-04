"""企业组织目录 API（模块 01 §9 · 01/FR-V2-3，v2.9.5）。

- GET  /directory/tree：目录树快照（Casdoor 消费，TTL 缓存 + 陈旧降级标注）
- POST /directory/refresh：强制刷新（automation.write）
- GET  /directory/binding：本工作区的组织绑定
- PUT  /directory/binding：绑定/换绑组织（automation.write + 审计）
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    current_workspace_id,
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
    model_config = ConfigDict(populate_by_name=True)

    casdoor_org_name: str = Field(min_length=1, max_length=120, alias="casdoorOrgName")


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


# ── 写路径代理（v2.11.0 薄管理页：千智转发 Casdoor Admin API，事实源不变） ──

from pydantic import ConfigDict as _ConfigDict


class GroupCreateBody(BaseModel):
    model_config = _ConfigDict(populate_by_name=True)

    name: str = Field(min_length=1, max_length=120)
    displayName: str = Field(min_length=1, max_length=120, alias="displayName")
    parentId: str = Field(default="", max_length=200, alias="parentId")


class GroupUpdateBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    displayName: str = Field(min_length=1, max_length=120, alias="displayName")


class GroupDeleteBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class MemberGroupBody(BaseModel):
    userName: str = Field(min_length=1, max_length=120, alias="userName")
    group: str = Field(min_length=1, max_length=200)


async def _require_binding() -> str:
    from fastapi import HTTPException as _HTTPException

    binding = await _get_binding(current_workspace_id())
    if not binding or not binding.enabled:
        raise _HTTPException(
            status_code=409,
            detail={"code": "workspace_not_bound", "message": "工作区未绑定组织目录"},
        )
    return binding.casdoor_org_name


@router.post(
    "/groups",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def create_group(body: GroupCreateBody, context: WorkspaceContext = Depends(current_workspace_context)):
    org = await _require_binding()
    from app.services.casdoor_directory_service import create_group as _create

    try:
        result = await _create(
            org,
            name=body.name,
            display_name=body.displayName,
            parent_id=body.parentId,
            actor_id=context.user.id if context.user else None,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Casdoor 写入失败: {str(exc)[:300]}") from exc
    return {"ok": True, "group": result if isinstance(result, dict) else None}


@router.patch(
    "/groups",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def update_group(body: GroupUpdateBody, context: WorkspaceContext = Depends(current_workspace_context)):
    org = await _require_binding()
    from app.services.casdoor_directory_service import update_group as _update

    try:
        result = await _update(
            org, name=body.name, display_name=body.displayName,
            actor_id=context.user.id if context.user else None,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Casdoor 写入失败: {str(exc)[:300]}") from exc
    return {"ok": True, "group": result if isinstance(result, dict) else None}


@router.delete(
    "/groups",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def delete_group(
    name: str = Query(..., min_length=1, max_length=120),
    context: WorkspaceContext = Depends(current_workspace_context),
):
    org = await _require_binding()
    from app.services.casdoor_directory_service import delete_group as _delete

    try:
        result = await _delete(org, name=name, actor_id=context.user.id if context.user else None)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Casdoor 删除失败: {str(exc)[:300]}") from exc
    return {"ok": True}


@router.post(
    "/groups/member",
    dependencies=[Depends(require_workspace_capability("automation.write")), Depends(require_csrf_token)],
)
async def set_member_group(body: MemberGroupBody, context: WorkspaceContext = Depends(current_workspace_context)):
    org = await _require_binding()
    from app.services.casdoor_directory_service import set_user_group as _set

    try:
        result = await _set(
            org,
            user_name=body.userName,
            group=body.group,
            actor_id=context.user.id if context.user else None,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Casdoor 成员归属失败: {str(exc)[:300]}") from exc
    return {"ok": True}
