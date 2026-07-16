"""MinIO-backed object storage service for uploaded knowledge files."""

import asyncio
import tempfile
from pathlib import Path

from minio import Minio
from minio.error import S3Error

from app.config import settings
from app.libs.logging import get_logger

logger = get_logger("service.object_storage")

WORKSPACE_OBJECT_ROOT = "workspace"


def _safe_object_segment(value: str, *, label: str) -> str:
    segment = str(value or "").strip()
    if not segment or segment in {".", ".."} or "/" in segment or "\\" in segment:
        raise ValueError(f"Invalid {label}")
    return segment


def build_workspace_object_prefix(workspace_id: str, category: str | None = None) -> str:
    """Return the canonical MinIO prefix for a workspace-owned asset domain."""
    safe_workspace_id = _safe_object_segment(workspace_id, label="workspace_id")
    prefix = f"{WORKSPACE_OBJECT_ROOT}/{safe_workspace_id}"
    if category:
        prefix = f"{prefix}/{_safe_object_segment(category, label='category')}"
    return f"{prefix}/"


def build_workspace_object_name(
    workspace_id: str,
    category: str,
    object_id: str,
    file_name: str,
    *,
    subfolder: str = "",
) -> str:
    """Build a workspace-scoped object key for current and future MinIO assets."""
    prefix = build_workspace_object_prefix(workspace_id, category).rstrip("/")
    if subfolder:
        prefix = f"{prefix}/{_safe_object_segment(subfolder, label='subfolder')}"
    safe_object_id = _safe_object_segment(object_id, label="object_id")
    safe_name = Path(file_name or "unknown").name
    if safe_name in {"", ".", ".."}:
        safe_name = "unknown"
    return f"{prefix}/{safe_object_id}_{safe_name}"


def object_belongs_to_workspace(object_name: str, workspace_id: str) -> bool:
    """Check the boundary before dereferencing a client-supplied object key."""
    try:
        return str(object_name or "").startswith(build_workspace_object_prefix(workspace_id))
    except ValueError:
        return False


def build_knowledge_upload_object_name(workspace_id: str, kb_id: str, file_id: str, file_name: str) -> str:
    safe_kb_id = _safe_object_segment(kb_id, label="knowledge_base_id")
    return build_workspace_object_name(
        workspace_id, "knowledge", file_id, file_name, subfolder=safe_kb_id
    )


def build_legacy_knowledge_upload_object_name(kb_id: str, file_id: str, file_name: str) -> str:
    """Build the pre-workspace key used only for existing document fallback."""
    safe_name = Path(file_name or "unknown").name
    return f"knowledge_uploads/{kb_id}/{file_id}_{safe_name}"


class ObjectStorageService:
    """Small async wrapper around the MinIO Python client."""

    def __init__(self):
        self.bucket = settings.minio_bucket
        self.client = Minio(
            endpoint=settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )

    async def ensure_bucket(self) -> None:
        exists = await asyncio.to_thread(self.client.bucket_exists, self.bucket)
        if exists:
            return
        await asyncio.to_thread(self.client.make_bucket, self.bucket)
        logger.info("Created MinIO bucket: %s", self.bucket)

    async def upload_bytes(self, object_name: str, data: bytes, content_type: str | None = None) -> None:
        from io import BytesIO

        last_error = None
        for attempt in range(1, 4):
            try:
                stream = BytesIO(data)
                await asyncio.to_thread(
                    self.client.put_object,
                    self.bucket,
                    object_name,
                    stream,
                    len(data),
                    content_type=content_type or "application/octet-stream",
                )
                logger.info("Uploaded object to MinIO: bucket=%s object=%s size=%d", self.bucket, object_name, len(data))
                return
            except Exception as e:
                last_error = e
                logger.warning("MinIO upload attempt %d/3 failed: %s", attempt, str(e)[:120])
                if attempt < 3:
                    await asyncio.sleep(1)
        raise last_error

    async def upload_workspace_bytes(
        self,
        *,
        workspace_id: str,
        category: str,
        object_id: str,
        file_name: str,
        data: bytes,
        content_type: str | None = None,
        subfolder: str = "",
    ) -> str:
        """Upload a new workspace-owned asset through the canonical key layout."""
        object_name = build_workspace_object_name(
            workspace_id,
            category,
            object_id,
            file_name,
            subfolder=subfolder,
        )
        await self.ensure_bucket()
        await self.upload_bytes(object_name, data, content_type=content_type)
        return object_name

    async def download_to_path(self, object_name: str, destination: str) -> None:
        last_error = None
        for attempt in range(1, 4):
            try:
                await asyncio.to_thread(self.client.fget_object, self.bucket, object_name, destination)
                logger.info("Downloaded object from MinIO: bucket=%s object=%s path=%s", self.bucket, object_name, destination)
                return
            except Exception as e:
                last_error = e
                logger.warning("MinIO download attempt %d/3 failed: %s", attempt, str(e)[:120])
                if attempt < 3:
                    await asyncio.sleep(1)
        raise last_error

    async def delete_object(self, object_name: str) -> None:
        try:
            await asyncio.to_thread(self.client.remove_object, self.bucket, object_name)
            logger.info("Deleted object from MinIO: bucket=%s object=%s", self.bucket, object_name)
        except S3Error as exc:
            if exc.code == "NoSuchKey":
                return
            raise

    async def download_to_temporary_path(self, object_name: str, suffix: str = "") -> str:
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        temp_path = temp_file.name
        temp_file.close()
        await self.download_to_path(object_name, temp_path)
        return temp_path

    def cleanup_temporary_path(self, temp_path: str) -> None:
        Path(temp_path).unlink(missing_ok=True)

    async def download_bytes(self, object_name: str) -> tuple[bytes, str]:
        """直接从 MinIO 下载对象字节内容。

        Args:
            object_name: MinIO 中的对象名称

        Returns:
            tuple[bytes, str]: (字节内容, 对象名称)
        """
        import asyncio
        from io import BytesIO

        async def _download():
            response = await asyncio.to_thread(
                self.client.get_object,
                self.bucket,
                object_name,
            )
            try:
                data = response.read()
            finally:
                response.close()
                response.release_conn()
            return data

        data = await _download()
        logger.info("Downloaded bytes from MinIO: bucket=%s object=%s size=%d", self.bucket, object_name, len(data))
        return data, object_name

    def generate_presigned_url(self, object_name: str, expires_hours: int = 24) -> str:
        """生成 MinIO 对象的 presigned URL。

        Args:
            object_name: MinIO 中的对象名称
            expires_hours: URL 有效期（小时），默认 24 小时

        Returns:
            str: 可公开访问的 presigned URL
        """
        from datetime import timedelta

        url = self.client.presigned_get_object(
            self.bucket,
            object_name,
            expires=timedelta(hours=expires_hours),
        )
        logger.debug("Generated presigned URL: object=%s expires_hours=%d", object_name, expires_hours)
        return url

    def is_minio_url(self, url: str) -> bool:
        """检查 URL 是否是 MinIO 存储的对象 URL。

        支持两种格式：
        - minio://bucket/object_name（内部协议）
        - http(s)://endpoint/bucket/object_name（HTTP URL）

        Args:
            url: 要检查的 URL

        Returns:
            bool: 是否是 MinIO URL
        """
        if url.startswith("minio://"):
            return True
        # 检查 URL 是否包含 MinIO endpoint 和 bucket
        endpoint = settings.minio_endpoint
        bucket = settings.minio_bucket
        endpoint_clean = endpoint.replace("http://", "").replace("https://", "")
        return endpoint_clean in url and f"/{bucket}/" in url

    def extract_object_name_from_url(self, url: str) -> str | None:
        """从 MinIO URL 中提取对象名称。

        Args:
            url: MinIO URL（minio:// 或 http:// 格式）

        Returns:
            str | None: 对象名称，如果无法提取则返回 None
        """
        # minio://bucket/object_name 格式
        if url.startswith("minio://"):
            # 去掉 minio:// 后，格式为 bucket/object_name
            path = url[len("minio://"):]
            parts = path.split("/", 1)
            if len(parts) > 1:
                return parts[1]
            return None
        # http(s)://endpoint/bucket/object_name 格式
        bucket = settings.minio_bucket
        bucket_marker = f"/{bucket}/"
        if bucket_marker in url:
            parts = url.split(bucket_marker, 1)
            if len(parts) > 1:
                return parts[1].split("?")[0]
        return None
