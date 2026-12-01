"""文件 API：临时上传 + 工作区文件库 CRUD。"""

import asyncio
import uuid
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from app.api.v1.identity import (
    WorkspaceContext,
    current_actor_context,
    current_workspace_context,
    current_workspace_id,
    require_csrf_token,
    require_workspace_capability,
)
from app.core.file_system.visibility import admin_viewed, is_admin_level
from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.services.identity_service import append_audit_log
from app.services.object_storage_service import ObjectStorageService, build_workspace_object_prefix
from app.services.resource_impact_service import ResourceImpactService

logger = get_logger("api.file")
router = APIRouter(dependencies=[Depends(current_workspace_context)])

storage = ObjectStorageService()


def _actor() -> tuple[str, bool]:
    """当前请求的 (用户 ID, 是否 Owner/Admin)。路由级依赖已确保身份可用。"""
    actor = current_actor_context()
    if actor is None or not actor.user_id:
        return "", is_admin_level(getattr(actor, "role", "") if actor else "")
    return actor.user_id, is_admin_level(actor.role)


async def _audit_admin_access(session, *, workspace_id: str, actor_id: str, records: list) -> None:
    """Owner/Admin 读取成员 personal 资源时落 resource.admin_access 审计（05 §9.3）。"""

    for record in records:
        if admin_viewed(record, user_id=actor_id):
            await append_audit_log(
                session,
                workspace_id=workspace_id,
                actor_id=actor_id,
                action="resource.admin_access",
                resource_type="file",
                resource_id=record.id,
                metadata={"resource_scope": "personal"},
            )

# 允许的文件类型（可按需扩展）
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB
# 工作区文件库最大 100MB
WORKSPACE_MAX_FILE_SIZE = 100 * 1024 * 1024
# 临时对象的资产域；真实前缀必须包含当前工作区。
TEMP_CATEGORY = "temp"


@router.post(
    "/upload",
    dependencies=[Depends(require_workspace_capability("file.write")), Depends(require_csrf_token)],
)
async def upload_file(file: UploadFile = File(...)):
    """上传临时文件到 MinIO，返回文件引用信息。"""
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")

    # 检查文件大小
    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail=f"文件大小超过限制（最大 {MAX_FILE_SIZE // 1024 // 1024}MB）")

    # 生成唯一文件名（带执行 ID 前缀，便于按执行清理）
    file_id = uuid.uuid4().hex[:12]
    suffix = Path(file.filename).suffix
    workspace_id = current_workspace_id()
    try:
        content_type = file.content_type or "application/octet-stream"
        object_name = await storage.upload_workspace_bytes(
            workspace_id=workspace_id,
            category=TEMP_CATEGORY,
            object_id=file_id,
            file_name=f"upload{suffix}",
            data=content,
            content_type=content_type,
        )
    except Exception as e:
        logger.error("文件上传失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="文件上传失败")

    # 返回文件引用（URL 格式，供后续节点使用）
    file_url = f"minio://{storage.bucket}/{object_name}"

    return {
        "id": file_id,
        "url": file_url,
        "name": file.filename,
        "size": len(content),
        "contentType": content_type,
    }


@router.post(
    "/upload-attachment",
    dependencies=[Depends(require_workspace_capability("file.write")), Depends(require_csrf_token)],
)
async def upload_attachment(file: UploadFile = File(...)):
    """上传对话附件并创建正式的工作区文件库资产。"""
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")

    # 检查文件大小
    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail=f"文件大小超过限制（最大 {MAX_FILE_SIZE // 1024 // 1024}MB）")

    try:
        async with session_factory.create_session() as session:
            from app.core.file_system.service import FileService

            actor = current_actor_context()
            content_type = file.content_type or "application/octet-stream"
            svc = FileService(session)
            actor = current_actor_context()
            # 05/FR-3：会话附件默认 personal（归属上传者），不依赖数据库默认值
            result = await svc.upload_file(
                workspace_id=current_workspace_id(),
                file_content=content,
                filename=file.filename,
                mime_type=content_type,
                context="chat_attachment",
                metadata={"source": "chat_attachment"},
                created_by=actor.user_id if actor else None,
                resource_scope="personal",
            )
            await session.commit()
    except Exception as e:
        logger.error("附件上传失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="附件上传失败")

    return {
        "id": result["id"],
        "url": f"minio://{storage.bucket}/{result['key']}",
        "name": result["name"],
        "size": result["size"],
        "contentType": content_type,
        "libraryFile": True,
    }


@router.delete(
    "/temp",
    dependencies=[Depends(require_workspace_capability("file.delete")), Depends(require_csrf_token)],
)
async def cleanup_temp_files():
    """只清理当前工作区的临时上传文件。"""
    try:
        prefix = build_workspace_object_prefix(current_workspace_id(), TEMP_CATEGORY)
        objects = await asyncio.to_thread(
            storage.client.list_objects,
            storage.bucket,
            prefix=prefix,
        )
        count = 0
        for obj in objects:
            await storage.delete_object(obj.object_name)
            count += 1
        logger.info("清理工作区临时文件完成: workspace=%s count=%d", current_workspace_id(), count)
        return {"deleted": count}
    except Exception as e:
        logger.error("清理临时文件失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="清理失败")


# ── 工作区文件库 CRUD ──────────────────────────────────────────────

# 临时 workspace_id，后续接入用户系统后替换
DEFAULT_WORKSPACE_ID = current_workspace_id


class FileRenameBody(BaseModel):
    name: str


class FileMoveBody(BaseModel):
    folder_id: str | None = None


class FileCreateBody(BaseModel):
    name: str
    content: str
    mime_type: str = "text/plain"
    folder_id: str | None = None
    resource_scope: Literal["team", "personal"] = "personal"


class FolderCreateBody(BaseModel):
    name: str
    folder_id: str | None = None
    resource_scope: Literal["team", "personal"] = "personal"


@router.post(
    "/workspace/upload",
    dependencies=[Depends(require_workspace_capability("file.write")), Depends(require_csrf_token)],
)
async def workspace_upload(
    file: UploadFile = File(...),
    folder_id: str | None = Query(None),
    resource_scope: Literal["team", "personal"] = Query("personal"),
):
    """上传文件到工作区文件库（持久化 + DB 记录）。"""
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")

    content = await file.read()
    if len(content) > WORKSPACE_MAX_FILE_SIZE:
        max_size_mb = WORKSPACE_MAX_FILE_SIZE // 1024 // 1024
        raise HTTPException(status_code=400, detail=f"文件大小超过限制（最大 {max_size_mb}MB）")

    try:
        async with session_factory.create_session() as session:
            from app.core.file_system.service import FileService

            svc = FileService(session)
            actor = current_actor_context()
            result = await svc.upload_file(
                workspace_id=DEFAULT_WORKSPACE_ID(),
                file_content=content,
                filename=file.filename,
                mime_type=file.content_type or "application/octet-stream",
                folder_id=folder_id,
                created_by=actor.user_id if actor else None,
                resource_scope=resource_scope,
            )
            await session.commit()
            return result
    except Exception as e:
        logger.error("工作区文件上传失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="文件上传失败")


@router.get("/workspace/list")
async def workspace_list_files(
    folder_id: str | None = Query(None),
    search: str = Query(""),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    context: WorkspaceContext = Depends(current_workspace_context),
):
    """列出工作区文件库中的文件。"""
    try:
        async with session_factory.create_session() as session:
            from app.core.file_system.service import FileService

            svc = FileService(session)
            actor_id, admin = _actor()
            result = await svc.list_files(
                workspace_id=DEFAULT_WORKSPACE_ID(),
                folder_id=folder_id,
                search=search,
                offset=offset,
                limit=limit,
                actor_user_id=actor_id,
                actor_is_owner_admin=admin,
            )
            personal_others = [
                f for f in result.files if f.resource_scope == "personal" and f.created_by != actor_id
            ]
            await _audit_admin_access(
                session, workspace_id=context.workspace_id, actor_id=actor_id, records=personal_others
            )
            await session.commit()
            return result
    except Exception as e:
        logger.error("列出文件失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="列出文件失败")


@router.get("/workspace/{file_id}")
async def workspace_get_file(file_id: str):
    """获取单个文件详情。"""
    try:
        async with session_factory.create_session() as session:
            from app.core.file_system.service import FileService

            svc = FileService(session)
            actor_id, admin = _actor()
            f = await svc.get_file(file_id, DEFAULT_WORKSPACE_ID(), actor_user_id=actor_id, actor_is_owner_admin=admin)
            if not f:
                raise HTTPException(status_code=404, detail="文件不存在")
            await _audit_admin_access(session, workspace_id=DEFAULT_WORKSPACE_ID(), actor_id=actor_id, records=[f])
            await session.commit()
            return {
                "id": f.id,
                "name": f.name,
                "size": f.size,
                "mime_type": f.mime_type,
                "folder_id": f.folder_id,
                "key": f.key,
                "metadata": f.metadata or {},
                "created_at": f.created_at.isoformat() if f.created_at else None,
                "updated_at": f.updated_at.isoformat() if f.updated_at else None,
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("获取文件失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="获取文件失败")


@router.get("/workspace/{file_id}/content")
async def workspace_get_file_content(file_id: str):
    """获取文件文本内容（从 MinIO 读取）。"""
    try:
        async with session_factory.create_session() as session:
            from app.core.file_system.service import FileService

            svc = FileService(session)
            actor_id, admin = _actor()
            f = await svc.get_file(file_id, DEFAULT_WORKSPACE_ID(), actor_user_id=actor_id, actor_is_owner_admin=admin)
            if not f:
                raise HTTPException(status_code=404, detail="文件不存在")
            await _audit_admin_access(session, workspace_id=DEFAULT_WORKSPACE_ID(), actor_id=actor_id, records=[f])
            await session.commit()
            content = (await svc.get_file_content(f)).decode("utf-8")
            return {"id": f.id, "name": f.name, "content": content, "mime_type": f.mime_type}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("读取文件内容失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="读取文件内容失败")


class FileContentUpdateBody(BaseModel):
    content: str


@router.put(
    "/workspace/{file_id}/content",
    dependencies=[Depends(require_workspace_capability("file.write")), Depends(require_csrf_token)],
)
async def workspace_update_file_content(file_id: str, body: FileContentUpdateBody):
    """更新文件文本内容（覆盖写入 MinIO）。"""
    try:
        async with session_factory.create_session() as session:
            from app.core.file_system.service import FileService

            svc = FileService(session)
            actor_id, admin = _actor()
            record = await svc.get_file(file_id, DEFAULT_WORKSPACE_ID(), actor_user_id=actor_id, actor_is_owner_admin=admin)
            if not record:
                raise ValueError("文件不存在")
            await _audit_admin_access(session, workspace_id=DEFAULT_WORKSPACE_ID(), actor_id=actor_id, records=[record])
            await svc.update_file_content(file_id, body.content, DEFAULT_WORKSPACE_ID())
            await session.commit()
            return {"success": True}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error("更新文件内容失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="更新文件内容失败")


@router.patch(
    "/workspace/{file_id}/rename",
    dependencies=[Depends(require_workspace_capability("file.write")), Depends(require_csrf_token)],
)
async def workspace_rename_file(file_id: str, body: FileRenameBody):
    """重命名文件。"""
    try:
        async with session_factory.create_session() as session:
            from app.core.file_system.service import FileService

            svc = FileService(session)
            actor_id, admin = _actor()
            record = await svc.get_file(file_id, DEFAULT_WORKSPACE_ID(), actor_user_id=actor_id, actor_is_owner_admin=admin)
            if not record:
                raise HTTPException(status_code=404, detail="文件不存在")
            await _audit_admin_access(session, workspace_id=DEFAULT_WORKSPACE_ID(), actor_id=actor_id, records=[record])
            f = await svc.rename_file(file_id, body.name, DEFAULT_WORKSPACE_ID())
            if not f:
                raise HTTPException(status_code=404, detail="文件不存在")
            await session.commit()
            return {"id": f.id, "name": f.name}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("重命名文件失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="重命名失败")


@router.patch(
    "/workspace/{file_id}/move",
    dependencies=[Depends(require_workspace_capability("file.write")), Depends(require_csrf_token)],
)
async def workspace_move_file(file_id: str, body: FileMoveBody):
    """移动文件到指定文件夹。"""
    try:
        async with session_factory.create_session() as session:
            from app.core.file_system.service import FileService

            svc = FileService(session)
            actor_id, admin = _actor()
            record = await svc.get_file(file_id, DEFAULT_WORKSPACE_ID(), actor_user_id=actor_id, actor_is_owner_admin=admin)
            if not record:
                raise HTTPException(status_code=404, detail="文件不存在")
            await _audit_admin_access(session, workspace_id=DEFAULT_WORKSPACE_ID(), actor_id=actor_id, records=[record])
            f = await svc.move_file(file_id, body.folder_id, DEFAULT_WORKSPACE_ID())
            if not f:
                raise HTTPException(status_code=404, detail="文件不存在")
            await session.commit()
            return {"id": f.id, "folder_id": f.folder_id}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("移动文件失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="移动失败")


@router.delete(
    "/workspace/{file_id}",
    dependencies=[Depends(require_workspace_capability("file.delete")), Depends(require_csrf_token)],
)
async def workspace_delete_file(
    file_id: str,
    context=Depends(current_workspace_context),
    impact_hash: str = Query(default="", alias="impactHash", max_length=64),
):
    """永久删除文件（DB + MinIO）。"""
    try:
        async with session_factory.create_session() as session:
            from app.core.file_system.service import FileService

            svc = FileService(session)
            actor_id, admin = _actor()
            record = await svc.get_file(file_id, context.workspace_id, actor_user_id=actor_id, actor_is_owner_admin=admin)
            if not record:
                raise ValueError("文件不存在")
            await _audit_admin_access(session, workspace_id=context.workspace_id, actor_id=actor_id, records=[record])
            if record.resource_scope == "team" and context.role not in {"owner", "admin"}:
                raise HTTPException(status_code=403, detail="团队共享文件仅工作区管理员或所有者可以删除")
            impact_service = ResourceImpactService(session)
            impact = await impact_service.file_impact(context.workspace_id, file_id)
            if impact["count"] and impact_hash != impact["impactHash"]:
                raise HTTPException(
                    status_code=409,
                    detail={"code": "resource_impact_confirmation_required", "impact": impact},
                )
            await impact_service.invalidate_file_documents(context.workspace_id, file_id)
            await svc.permanent_delete_file(file_id, context.workspace_id)
            await session.commit()
            return {"success": True}
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error("删除文件失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="删除失败")


@router.get("/workspace/{file_id}/impact")
async def workspace_file_impact(
    file_id: str,
    context=Depends(require_workspace_capability("file.delete")),
):
    async with session_factory.create_session() as session:
        from app.core.file_system.service import FileService

        svc = FileService(session)
        actor_id, admin = _actor()
        record = await svc.get_file(file_id, context.workspace_id, actor_user_id=actor_id, actor_is_owner_admin=admin)
        if not record:
            raise HTTPException(status_code=404, detail="文件不存在")
        await _audit_admin_access(session, workspace_id=context.workspace_id, actor_id=actor_id, records=[record])
        await session.commit()
        return await ResourceImpactService(session).file_impact(context.workspace_id, file_id)


@router.post(
    "/workspace/create",
    dependencies=[Depends(require_workspace_capability("file.write")), Depends(require_csrf_token)],
)
async def workspace_create_file(body: FileCreateBody, context=Depends(current_workspace_context)):
    """创建新文件（文本内容）。"""
    try:
        async with session_factory.create_session() as session:
            from app.core.file_system.service import FileService

            svc = FileService(session)
            result = await svc.create_file(
                workspace_id=DEFAULT_WORKSPACE_ID(),
                name=body.name,
                content=body.content.encode("utf-8"),
                mime_type=body.mime_type,
                folder_id=body.folder_id,
                created_by=context.user.id if context.user else None,
                resource_scope=body.resource_scope,
            )
            await session.commit()
            return result
    except Exception as e:
        logger.error("创建文件失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="创建文件失败")


@router.post(
    "/workspace/folder",
    dependencies=[Depends(require_workspace_capability("file.write")), Depends(require_csrf_token)],
)
async def workspace_create_folder(body: FolderCreateBody, context=Depends(current_workspace_context)):
    """创建文件夹。"""
    try:
        async with session_factory.create_session() as session:
            from app.core.file_system.service import FileService

            svc = FileService(session)
            result = await svc.create_folder(
                workspace_id=DEFAULT_WORKSPACE_ID(),
                name=body.name,
                parent_id=body.folder_id,
                created_by=context.user.id if context.user else None,
                resource_scope=body.resource_scope,
            )
            await session.commit()
            return result
    except Exception as e:
        logger.error("创建文件夹失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="创建文件夹失败")


@router.get("/workspace/{file_id}/download")
async def workspace_download_file(
    file_id: str,
    _: object = Depends(require_workspace_capability("file.read")),
):
    """Proxy an authorized workspace file download instead of exposing MinIO URLs."""
    try:
        async with session_factory.create_session() as session:
            from app.core.file_system.service import FileService

            svc = FileService(session)
            actor_id, admin = _actor()
            f = await svc.get_file(file_id, DEFAULT_WORKSPACE_ID(), actor_user_id=actor_id, actor_is_owner_admin=admin)
            if not f:
                raise HTTPException(status_code=404, detail="文件不存在")
            await _audit_admin_access(session, workspace_id=DEFAULT_WORKSPACE_ID(), actor_id=actor_id, records=[f])
            await session.commit()

            content = await svc.get_file_content(f)
            ascii_name = quote(f.name or "download", safe="")
            return StreamingResponse(
                iter([content]),
                media_type=f.mime_type or "application/octet-stream",
                headers={
                    "Content-Disposition": f"attachment; filename*=UTF-8''{ascii_name}",
                    "Content-Length": str(len(content)),
                    "Cache-Control": "private, no-store",
                },
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("获取下载链接失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="获取下载链接失败")


# 可安全内嵌预览的 MIME；Office 二进制（openxml / msword 等）一律不在此列。
# 与前端 isPreviewableFile 判定保持一致，后端独立兜底，不能只靠前端过滤。
INLINE_PREVIEW_MIME_PREFIXES = ("text/", "image/")
INLINE_PREVIEW_MIME_TYPES = {
    "application/pdf", "application/json", "application/xml", "application/javascript",
}
INLINE_PREVIEW_EXTS = {
    "md", "txt", "csv", "json", "yaml", "yml", "html", "pdf",
    "png", "jpg", "jpeg", "gif", "webp", "bmp",
}


def is_inline_previewable(mime_type: str, name: str) -> bool:
    """判断文件能否在沙箱 iframe / img 中安全内嵌预览。"""
    mime = (mime_type or "").lower()
    if "svg" in mime:  # SVG 可带脚本，不进内嵌白名单
        return False
    if mime.startswith(INLINE_PREVIEW_MIME_PREFIXES) or mime in INLINE_PREVIEW_MIME_TYPES:
        return True
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return ext in INLINE_PREVIEW_EXTS


@router.get("/workspace/{file_id}/preview")
async def workspace_preview_file(
    file_id: str,
    _: object = Depends(require_workspace_capability("file.read")),
):
    """同一工作区内的只读内嵌预览：鉴权 + 归属校验 + 沙箱响应头。

    只服务文本 / 图片 / PDF；Office 二进制返回 415，走下载引导。
    """
    try:
        async with session_factory.create_session() as session:
            from app.core.file_system.service import FileService

            svc = FileService(session)
            actor_id, admin = _actor()
            f = await svc.get_file(file_id, DEFAULT_WORKSPACE_ID(), actor_user_id=actor_id, actor_is_owner_admin=admin)
            if not f:
                raise HTTPException(status_code=404, detail="文件不存在")
            await _audit_admin_access(session, workspace_id=DEFAULT_WORKSPACE_ID(), actor_id=actor_id, records=[f])
            await session.commit()

            mime_type = f.mime_type or "application/octet-stream"
            if not is_inline_previewable(mime_type, f.name or ""):
                raise HTTPException(status_code=415, detail="该类型不支持内嵌预览，请下载后查看")

            content = await svc.get_file_content(f)
            ascii_name = quote(f.name or "preview", safe="")
            headers = {
                "Content-Disposition": f"inline; filename*=UTF-8''{ascii_name}",
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
            }
            # 仅 HTML 设沙箱 CSP（禁脚本，阻断 XSS 外带数据）。PDF/图片不加 sandbox：
            # Chromium 内置 PDF 查看器在 sandbox 下会显示「此页面已被阻止」。
            if mime_type.startswith("text/html"):
                headers["Content-Security-Policy"] = (
                    "sandbox; default-src 'none'; style-src 'unsafe-inline'; "
                    "img-src data: blob:; media-src data: blob:"
                )
            return Response(content=content, media_type=mime_type, headers=headers)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("文件预览失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="文件预览失败") from e
