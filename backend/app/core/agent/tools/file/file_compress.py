"""文件压缩工具 - 将多个文件压缩为 zip 归档。"""

from __future__ import annotations

import io
import uuid
import zipfile
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.file._ownership import actor_file_ownership
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.core.file_system.storage import FileStorageService
from app.libs.logging import get_logger
from app.models.workspace_file import WorkspaceFile

logger = get_logger("file_system.tools.file_compress")


class _FileCompressInput(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    file_ids: list[str] = Field(description="要压缩的文件 ID 列表")
    name: str | None = Field(default=None, description="压缩包文件名（可选，默认为 archive.zip）")
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")


async def _file_compress_executor(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    """将多个文件压缩为 zip 归档并保存到工作区。"""
    file_ids = payload.get("file_ids", [])
    if not file_ids:
        return AgentToolExecutionResult(ok=False, summary="缺少 file_ids 参数")
    if not isinstance(file_ids, list):
        return AgentToolExecutionResult(ok=False, summary="file_ids 必须是字符串数组")

    archive_name = (payload.get("name") or "archive.zip").strip() or "archive.zip"
    if not archive_name.endswith(".zip"):
        archive_name += ".zip"

    try:
        workspace_id = payload.get("workspace_id") or payload.get("workspaceId") or ""

        file_service = FileService(session)

        # 在内存中创建 zip 文件
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            for fid in file_ids:
                file_record = await file_service.get_file(fid, workspace_id)
                if not file_record:
                    logger.warning("压缩时跳过不存在的文件: %s", fid)
                    continue

                file_bytes = await file_service.get_file_content(fid, workspace_id)
                zf.writestr(file_record.name, file_bytes)

        zip_bytes = zip_buffer.getvalue()

        # 上传 zip 到存储
        file_id = f"file_{uuid.uuid4().hex[:12]}"
        storage = FileStorageService()
        key = await storage.upload_file(workspace_id, file_id, archive_name, zip_bytes, "application/zip")

        # 创建数据库记录
        record = WorkspaceFile(
            id=file_id,
            workspace_id=workspace_id,
            name=archive_name,
            key=key,
            mime_type="application/zip",
            size=len(zip_bytes),
            metadata={
                "type": "archive",
                "archived_file_ids": file_ids,
                "file_count": len(file_ids),
            },
    **actor_file_ownership(),
        )
        session.add(record)
        await session.flush()

        return AgentToolExecutionResult(
            ok=True,
            summary=f"压缩文件 {archive_name} 创建成功",
            data={
                "id": record.id,
                "name": record.name,
                "size": record.size,
                "mime_type": record.mime_type,
                "created_at": str(record.created_at),
                "metadata": record.metadata or {},
            },
        )
    except Exception as e:
        logger.error("文件压缩失败: error=%s", str(e)[:200])
        return AgentToolExecutionResult(
            ok=False,
            summary=f"文件压缩失败：{str(e)[:200]}",
            errors=[str(e)[:200]],
        )


def register_file_compress_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_compress",
        title="文件压缩",
        description="将多个文件压缩为 zip 归档。返回压缩后的文件元数据。",
        input_model=_FileCompressInput,
        executor=_file_compress_executor,
        category="file",
    ))
