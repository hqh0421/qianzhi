"""文件压缩工具 — 将多个文件压缩为 zip 归档。"""

from __future__ import annotations

import io
import uuid
import zipfile

from sqlalchemy.ext.asyncio import AsyncSession

from typing import Any

from pydantic import BaseModel, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.core.file_system.storage import FileStorageService
from app.libs.logging import get_logger
from app.models.workspace_file import WorkspaceFile

logger = get_logger("file_system.tools.file_compress")


class FileCompressTool:
    """将多个文件压缩为 zip 归档并保存到工作区。"""

    name: str = "file_compress"
    description: str = "将多个文件压缩为 zip 归档。返回压缩后的文件元数据。"
    parameters: dict = {
        "type": "object",
        "properties": {
            "file_ids": {
                "type": "array",
                "items": {"type": "string"},
                "description": "要压缩的文件 ID 列表",
            },
            "name": {
                "type": "string",
                "description": "压缩包文件名（可选，默认为 archive.zip）",
            },
        },
        "required": ["file_ids"],
    }

    async def execute(self, params: dict, context: dict) -> dict:
        """执行文件压缩。

        Args:
            params: 工具参数，包含 file_ids 列表和可选的 name
            context: 执行上下文，包含 session、workspace_id 等

        Returns:
            dict: 压缩包文件元数据
        """
        file_ids = params.get("file_ids", [])
        if not file_ids:
            return {"success": False, "error": "缺少 file_ids 参数"}
        if not isinstance(file_ids, list):
            return {"success": False, "error": "file_ids 必须是字符串数组"}

        archive_name = params.get("name", "archive.zip").strip() or "archive.zip"
        if not archive_name.endswith(".zip"):
            archive_name += ".zip"

        try:
            session: AsyncSession = context["session"]
            workspace_id = context.get("workspace_id", "")

            file_service = FileService(session)

            # 在内存中创建 zip 文件
            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                for fid in file_ids:
                    file_record = await file_service.get_file(fid)
                    if not file_record:
                        logger.warning("压缩时跳过不存在的文件: %s", fid)
                        continue

                    file_bytes = await file_service.get_file_content(fid)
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
            )
            session.add(record)
            await session.flush()

            return {
                "success": True,
                "id": record.id,
                "name": record.name,
                "size": record.size,
                "mime_type": record.mime_type,
                "created_at": str(record.created_at),
                "metadata": record.metadata or {},
            }
        except Exception as e:
            logger.error("文件压缩失败: error=%s", str(e)[:200])
            return {"success": False, "error": str(e)[:200]}


# ---------------------------------------------------------------------------
# Pydantic Input model, executor, and register function
# ---------------------------------------------------------------------------

class _FileCompressInput(BaseModel):
    file_ids: list[str] = Field(description="要压缩的文件 ID 列表")
    name: str | None = Field(default=None, description="压缩包文件名（可选，默认为 archive.zip）")


async def _file_compress_executor(params: _FileCompressInput, context: dict[str, Any]) -> dict[str, Any]:
    tool = FileCompressTool()
    return await tool.execute(params.model_dump(), context)


def register_file_compress_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_compress",
        title="文件压缩",
        description="将多个文件压缩为 zip 归档。返回压缩后的文件元数据。",
        input_model=_FileCompressInput,
        executor=_file_compress_executor,
        category="file",
    ))
