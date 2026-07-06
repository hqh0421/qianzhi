"""文件存储服务 — MinIO 存储的轻量包装，提供工作区前缀隔离。"""

from __future__ import annotations

from pathlib import Path

from app.libs.logging import get_logger
from app.services.object_storage_service import ObjectStorageService

logger = get_logger("core.file_system.storage")


class FileStorageService:
    """文件存储服务，基于 ObjectStorageService 提供工作区级别的存储隔离。"""

    def __init__(self) -> None:
        self._storage = ObjectStorageService()

    async def upload_file(
        self,
        workspace_id: str,
        file_id: str,
        filename: str,
        data: bytes,
        mime_type: str,
        subfolder: str = "",
    ) -> str:
        """上传文件到 MinIO。

        存储路径格式：workspace/{workspace_id}/{subfolder}/{file_id}_{safe_name}
        subfolder 为空时退化为 workspace/{workspace_id}/{file_id}_{safe_name}
        """
        safe_name = Path(filename or "unknown").name
        prefix = f"workspace/{workspace_id}/{subfolder}" if subfolder else f"workspace/{workspace_id}"
        key = f"{prefix}/{file_id}_{safe_name}"
        await self._storage.ensure_bucket()
        await self._storage.upload_bytes(key, data, content_type=mime_type or "application/octet-stream")
        logger.info("Uploaded file: key=%s size=%d", key, len(data))
        return key

    async def download_file(self, key: str) -> bytes:
        """根据 key 下载文件内容。"""
        data, _ = await self._storage.download_bytes(key)
        return data

    async def delete_file(self, key: str) -> None:
        """根据 key 删除文件。"""
        await self._storage.delete_object(key)

    async def get_presigned_url(self, key: str, expires_hours: int = 24) -> str:
        """生成 presigned URL。"""
        return self._storage.generate_presigned_url(key, expires_hours=expires_hours)

    async def ensure_bucket(self) -> None:
        """确保 bucket 存在。"""
        await self._storage.ensure_bucket()
