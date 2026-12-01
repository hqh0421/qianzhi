"""文件系统服务 — 文件 CRUD、上传下载和管理。"""

from __future__ import annotations

import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.identity import current_actor_context

from app.core.file_system.schemas import (
    FileListItem,
    FileListResponse,
)
from app.core.file_system.storage import FileStorageService
from app.core.file_system.visibility import is_admin_level, is_visible, visible_condition
from app.libs.logging import get_logger
from app.models.workspace_file import WorkspaceFile

logger = get_logger("core.file_system.service")

MAX_FILE_SIZE = 100 * 1024 * 1024  # 100MB


class FileService:
    """文件系统 CRUD 服务。"""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._storage = FileStorageService()

    @staticmethod
    def _extract_subfolder(key: str, workspace_id: str, file_id: str) -> str:
        """从 MinIO key 中提取子目录名。

        新 key 格式：workspace/{workspace_id}/files/{subfolder}/{file_id}_{name}
        旧 key 格式：workspace/{workspace_id}/{subfolder}/{file_id}_{name}
        返回 subfolder（可能为空字符串）。
        """
        current_prefix = f"workspace/{workspace_id}/files/"
        legacy_prefix = f"workspace/{workspace_id}/"
        prefix = current_prefix if key and key.startswith(current_prefix) else legacy_prefix
        if key and key.startswith(prefix):
            remainder = key[len(prefix):]
            parts = remainder.split("/", 1)
            if len(parts) == 2 and parts[0]:
                return parts[0]
        return ""

    async def upload_file(
        self,
        workspace_id: str,
        file_content: bytes | None = None,
        filename: str = "unknown",
        mime_type: str = "application/octet-stream",
        folder_id: str | None = None,
        created_by: str | None = None,
        resource_scope: str = "team",
        context: str = "workspace",
        metadata: dict | None = None,
        file: "UploadFile | None" = None,
    ) -> dict:
        """上传文件到工作区。

        支持两种调用方式：
        1. 传入 file_content + filename + mime_type（API 层已读取内容）
        2. 传入 file: UploadFile 对象（兼容旧调用）
        """
        if file is not None:
            file_content = await file.read()
            filename = file.filename or "unknown"
            mime_type = file.content_type or "application/octet-stream"

        if not file_content:
            raise ValueError("文件内容为空")
        if len(file_content) > MAX_FILE_SIZE:
            raise ValueError(f"文件大小超过限制（最大 {MAX_FILE_SIZE // 1024 // 1024}MB）")

        file_id = f"file_{uuid.uuid4().hex[:12]}"

        # 解析文件夹名称作为 MinIO 子目录
        subfolder = ""
        if folder_id:
            folder_record = await self.get_file(folder_id)
            if folder_record:
                subfolder = Path(folder_record.name).name

        # 上传到存储
        key = await self._storage.upload_file(
            workspace_id,
            file_id,
            filename,
            file_content,
            mime_type,
            subfolder=subfolder,
        )

        # 创建数据库记录
        record = WorkspaceFile(
            id=file_id,
            workspace_id=workspace_id,
            name=filename,
            key=key,
            mime_type=mime_type,
            size=len(file_content),
            folder_id=folder_id,
            created_by=created_by,
            resource_scope=resource_scope if resource_scope in {"team", "personal"} else "team",
            context=context,
            meta=metadata or {},
        )
        self._session.add(record)
        await self._session.flush()

        # 生成 presigned URL
        url = await self._storage.get_presigned_url(key)

        logger.info("Uploaded file: id=%s name=%s workspace=%s", file_id, filename, workspace_id)

        return {
            "id": record.id,
            "name": record.name,
            "size": record.size,
            "mime_type": record.mime_type,
            "key": record.key,
            "folder_id": record.folder_id,
            "created_at": record.created_at.isoformat() if record.created_at else None,
            "url": url,
        }

    async def list_files(
        self,
        workspace_id: str,
        folder_id: str | None = None,
        search: str = "",
        offset: int = 0,
        limit: int = 100,
        *,
        actor_user_id: str | None = None,
        actor_is_owner_admin: bool = False,
    ) -> FileListResponse:
        """列出工作区文件。

        Args:
            workspace_id: 工作区 ID
            folder_id: 文件夹 ID（None 表示根目录）
            search: 搜索关键词（匹配文件名）
            offset: 偏移量
            limit: 每页数量
            actor_user_id: 当前操作者；提供时应用可见集合过滤
              （05/FR-2：team 全部 + 自己的 personal；管理员另可读成员 personal）
            actor_is_owner_admin: 操作者是否 Owner/Admin

        Returns:
            文件列表响应
        """
        stmt = (
            select(WorkspaceFile)
            .where(
                WorkspaceFile.workspace_id == workspace_id,
                WorkspaceFile.deleted_at.is_(None),
            )
        )

        # 可见集合（05/FR-2）：team 全部 + 自己的 personal（管理员另可读成员 personal）
        if actor_user_id:
            stmt = stmt.where(
                visible_condition(
                    WorkspaceFile,
                    user_id=actor_user_id,
                    admin_level=actor_is_owner_admin,
                )
            )

        # 文件夹过滤
        if folder_id is None:
            stmt = stmt.where(WorkspaceFile.folder_id.is_(None))
        else:
            stmt = stmt.where(WorkspaceFile.folder_id == folder_id)

        # 搜索过滤
        if search:
            stmt = stmt.where(WorkspaceFile.name.ilike(f"%{search}%"))

        # 总数
        count_stmt = (
            select(func.count())
            .select_from(stmt.subquery())
        )
        total_result = await self._session.execute(count_stmt)
        total = total_result.scalar_one()

        # 分页
        stmt = stmt.order_by(WorkspaceFile.created_at.desc()).offset(offset).limit(limit)
        result = await self._session.execute(stmt)
        records = list(result.scalars().all())

        files = [
            FileListItem(
                id=r.id,
                name=r.name,
                size=r.size,
                mime_type=r.mime_type,
                folder_id=r.folder_id,
                created_at=r.created_at,
                updated_at=r.updated_at,
                metadata=r.meta or {},
                created_by=r.created_by,
                resource_scope=r.resource_scope or "team",
            )
            for r in records
        ]

        return FileListResponse(files=files, total=total)

    async def get_file(
        self,
        file_id: str,
        workspace_id: str | None = None,
        *,
        actor_user_id: str | None = None,
        actor_is_owner_admin: bool = False,
    ) -> WorkspaceFile | None:
        """获取文件记录。

        05/FR-2：提供 actor 时应用可见集合；personal 资源对非创建者非管理员
        返回 None（与"不存在"一致，不泄露存在性）。
        未显式提供 actor 时回退请求上下文（与 KnowledgeService 同口径）；
        无请求上下文 = 系统视角不过滤（后台任务/治理接管）。
        """
        if actor_user_id is None:
            actor = current_actor_context()
            if actor is not None and actor.user_id:
                actor_user_id = actor.user_id
                actor_is_owner_admin = is_admin_level(actor.role)
        stmt = select(WorkspaceFile).where(WorkspaceFile.id == file_id, WorkspaceFile.deleted_at.is_(None))
        if workspace_id:
            stmt = stmt.where(WorkspaceFile.workspace_id == workspace_id)
        result = await self._session.execute(stmt)
        record = result.scalar_one_or_none()
        if record is None:
            return None
        if actor_user_id and not is_visible(
            record, user_id=actor_user_id, admin_level=actor_is_owner_admin
        ):
            # 05/FR-4：越权探测留审计——只记 ID 与归属元数据，不记文件名/内容；
            # 响应侧仍与"不存在"完全一致（统一 404）。审计失败不影响拒绝语义。
            try:
                from app.services.identity_service import append_audit_log

                await append_audit_log(
                    self._session,
                    workspace_id=record.workspace_id,
                    actor_id=actor_user_id,
                    action="access.denied",
                    resource_type="file",
                    resource_id=file_id,
                    metadata={"reason": "scope", "resource_scope": record.resource_scope},
                )
                await self._session.flush()
            except Exception:
                logger.warning("Failed to append access.denied audit: file=%s", file_id)
            return None
        return record

    async def update_file_content(self, file_id: str, content: str, workspace_id: str | None = None) -> None:
        """覆盖写入文件文本内容。"""
        record = await self.get_file(file_id, workspace_id)
        if not record:
            raise ValueError("文件不存在")

        data = content.encode("utf-8")
        subfolder = self._extract_subfolder(record.key, record.workspace_id, record.id)
        new_key = await self._storage.upload_file(
            record.workspace_id, record.id, record.name, data, record.mime_type or "text/plain",
            subfolder=subfolder,
        )
        # 删除旧 key（如果不同）
        if record.key and record.key != new_key:
            try:
                await self._storage.delete_file(record.key)
            except Exception:
                pass
        record.key = new_key
        record.size = len(data)
        await self._session.flush()
        logger.info("Updated file content: id=%s size=%d", file_id, len(data))

    async def rename_file(self, file_id: str, new_name: str, workspace_id: str | None = None) -> WorkspaceFile:
        """重命名文件。

        同时更新存储 key 以匹配新文件名。
        """
        record = await self.get_file(file_id, workspace_id)
        if not record:
            raise ValueError("文件不存在")

        # 更新存储 key（保留子目录路径）
        old_key = record.key
        subfolder = self._extract_subfolder(old_key, record.workspace_id, record.id)

        # 重新上传到新 key（MinIO 不支持直接重命名）
        data = await self._storage.download_file(old_key)
        new_key = await self._storage.upload_file(
            record.workspace_id, record.id, new_name, data, record.mime_type,
            subfolder=subfolder,
        )
        if old_key != new_key:
            await self._storage.delete_file(old_key)

        record.name = new_name
        record.key = new_key
        await self._session.flush()

        logger.info("Renamed file: id=%s new_name=%s", file_id, new_name)
        return record

    async def move_file(self, file_id: str, folder_id: str | None, workspace_id: str | None = None) -> WorkspaceFile:
        """移动文件到目标文件夹。"""
        record = await self.get_file(file_id, workspace_id)
        if not record:
            raise ValueError("文件不存在")
        if folder_id and not await self.get_file(folder_id, workspace_id):
            raise ValueError("目标文件夹不存在")

        record.folder_id = folder_id
        await self._session.flush()

        logger.info("Moved file: id=%s folder_id=%s", file_id, folder_id)
        return record

    async def delete_file(self, file_id: str, workspace_id: str | None = None) -> None:
        """软删除文件（设置 deleted_at）。"""
        record = await self.get_file(file_id, workspace_id)
        if not record:
            raise ValueError("文件不存在")

        record.deleted_at = datetime.now(timezone.utc)
        await self._session.flush()

        logger.info("Soft deleted file: id=%s", file_id)

    async def permanent_delete_file(self, file_id: str, workspace_id: str | None = None) -> None:
        """永久删除文件（从数据库和存储中彻底移除）。"""
        record = await self.get_file(file_id, workspace_id)
        if not record:
            raise ValueError("文件不存在")

        # 从存储中删除
        if record.key:
            try:
                await self._storage.delete_file(record.key)
            except Exception as e:
                logger.warning("Failed to delete file from storage: key=%s error=%s", record.key, str(e))

        # 从数据库中删除
        await self._session.delete(record)
        await self._session.flush()

        logger.info("Permanently deleted file: id=%s", file_id)

    async def create_folder(
        self,
        workspace_id: str,
        name: str,
        parent_id: str | None = None,
        created_by: str | None = None,
        resource_scope: str = "team",
    ) -> WorkspaceFile:
        """创建文件夹。

        文件夹在数据库中以 size=0、mime_type="folder" 的记录表示，无需上传到存储。
        """
        file_id = f"file_{uuid.uuid4().hex[:12]}"

        record = WorkspaceFile(
            id=file_id,
            workspace_id=workspace_id,
            name=name,
            key="",
            mime_type="folder",
            size=0,
            folder_id=parent_id,
            created_by=created_by,
            resource_scope=resource_scope if resource_scope in {"team", "personal"} else "team",
        )
        self._session.add(record)
        await self._session.flush()

        logger.info("Created folder: id=%s name=%s workspace=%s", file_id, name, workspace_id)
        return record

    async def create_file(
        self,
        workspace_id: str,
        name: str,
        content: bytes,
        mime_type: str = "text/plain",
        folder_id: str | None = None,
        created_by: str | None = None,
        resource_scope: str = "team",
        context: str = "workspace",
        metadata: dict | None = None,
    ) -> dict:
        """创建新文件（文本内容），写入存储并创建 DB 记录。"""
        file_id = f"file_{uuid.uuid4().hex[:12]}"

        # 解析文件夹名称作为 MinIO 子目录
        subfolder = ""
        if folder_id:
            folder_record = await self.get_file(folder_id)
            if folder_record:
                subfolder = Path(folder_record.name).name

        key = await self._storage.upload_file(workspace_id, file_id, name, content, mime_type, subfolder=subfolder)

        record = WorkspaceFile(
            id=file_id,
            workspace_id=workspace_id,
            name=name,
            key=key,
            mime_type=mime_type,
            size=len(content),
            folder_id=folder_id,
            created_by=created_by,
            resource_scope=resource_scope if resource_scope in {"team", "personal"} else "team",
            context=context,
            meta=metadata or {},
        )
        self._session.add(record)
        await self._session.flush()

        logger.info("Created file: id=%s name=%s size=%d workspace=%s", file_id, name, len(content), workspace_id)
        return {
            "id": record.id,
            "name": record.name,
            "size": record.size,
            "mime_type": record.mime_type,
            "key": record.key,
            "folder_id": record.folder_id,
            "created_at": record.created_at.isoformat() if record.created_at else None,
        }

    async def get_file_content(self, file: WorkspaceFile | str, workspace_id: str | None = None) -> bytes:
        """从存储下载文件内容。传 file_id 时必须带 workspace_id 才能形成租户隔离。"""
        record = file if isinstance(file, WorkspaceFile) else await self.get_file(file, workspace_id)
        if not record:
            raise ValueError("文件不存在")
        if not record.key:
            raise ValueError("文件无存储 key（可能是文件夹）")

        return await self._storage.download_file(record.key)

    async def download_as_temp(self, file_id: str, workspace_id: str | None = None) -> str:
        """下载文件到临时路径（供解析器使用）。

        Returns:
            临时文件的路径
        """
        record = await self.get_file(file_id, workspace_id)
        if not record:
            raise ValueError("文件不存在")
        if not record.key:
            raise ValueError("文件无存储 key（可能是文件夹）")

        suffix = Path(record.name).suffix if record.name else ""
        data = await self._storage.download_file(record.key)

        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        temp_path = temp_file.name
        try:
            temp_file.write(data)
        finally:
            temp_file.close()

        logger.info("Downloaded file to temp: id=%s path=%s", file_id, temp_path)
        return temp_path
