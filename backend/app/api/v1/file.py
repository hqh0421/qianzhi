"""通用文件上传 API：临时存储到 MinIO，工作流执行完后清理。"""

import asyncio
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.libs.logging import get_logger
from app.services.object_storage_service import ObjectStorageService

logger = get_logger("api.file")
router = APIRouter()

storage = ObjectStorageService()

# 允许的文件类型（可按需扩展）
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB
# 临时文件前缀，便于批量清理
TEMP_PREFIX = "temp/"
# 对话附件前缀，持久化存储
CHAT_ATTACHMENT_PREFIX = "chat_attachments/"


@router.post("/upload")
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
    object_name = f"{TEMP_PREFIX}{file_id}{suffix}"

    try:
        await storage.ensure_bucket()
        content_type = file.content_type or "application/octet-stream"
        await storage.upload_bytes(object_name, content, content_type=content_type)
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


@router.post("/upload-attachment")
async def upload_attachment(file: UploadFile = File(...)):
    """上传对话附件到 MinIO（持久化存储，不自动清理）。

    用于新对话和工作流助手的文件上传，文件存储在 chat_attachments/ 前缀下。
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")

    # 检查文件大小
    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail=f"文件大小超过限制（最大 {MAX_FILE_SIZE // 1024 // 1024}MB）")

    # 生成唯一文件名（按日期分目录）
    file_id = uuid.uuid4().hex[:12]
    suffix = Path(file.filename).suffix
    from datetime import datetime
    date_prefix = datetime.now().strftime("%Y/%m/%d")
    object_name = f"{CHAT_ATTACHMENT_PREFIX}{date_prefix}/{file_id}{suffix}"

    try:
        await storage.ensure_bucket()
        content_type = file.content_type or "application/octet-stream"
        await storage.upload_bytes(object_name, content, content_type=content_type)
    except Exception as e:
        logger.error("附件上传失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="附件上传失败")

    # 返回文件引用
    file_url = f"minio://{storage.bucket}/{object_name}"

    return {
        "id": file_id,
        "url": file_url,
        "name": file.filename,
        "size": len(content),
        "contentType": content_type,
    }


@router.delete("/temp")
async def cleanup_temp_files():
    """清理所有临时上传文件（工作流执行完后调用）。"""
    try:
        from minio.error import S3Error
        objects = await asyncio.to_thread(
            storage.client.list_objects,
            storage.bucket,
            prefix=TEMP_PREFIX,
        )
        count = 0
        for obj in objects:
            await storage.delete_object(obj.object_name)
            count += 1
        logger.info("清理临时文件完成: count=%d", count)
        return {"deleted": count}
    except Exception as e:
        logger.error("清理临时文件失败: %s", str(e)[:200])
        raise HTTPException(status_code=500, detail="清理失败")
