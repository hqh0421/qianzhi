"""MinIO-backed object storage service for uploaded knowledge files."""

import asyncio
import tempfile
from pathlib import Path

from minio import Minio
from minio.error import S3Error

from app.config import settings
from app.libs.logging import get_logger

logger = get_logger("service.object_storage")


def build_knowledge_upload_object_name(kb_id: str, file_id: str, file_name: str) -> str:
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
