"""文件解压工具 — 解压 zip 归档并提取所有文件。"""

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

logger = get_logger("file_system.tools.file_decompress")


class FileDecompressTool:
    """解压 zip 文件，将其中的所有文件提取并保存到工作区。"""

    name: str = "file_decompress"
    description: str = "解压 zip 归档文件，将所有内容文件提取并保存到当前工作区。返回创建的文件列表。"
    parameters: dict = {
        "type": "object",
        "properties": {
            "file_id": {
                "type": "string",
                "description": "zip 文件的 ID",
            },
        },
        "required": ["file_id"],
    }

    async def execute(self, params: dict, context: dict) -> dict:
        """执行文件解压。

        Args:
            params: 工具参数，包含 file_id
            context: 执行上下文，包含 session、workspace_id 等

        Returns:
            dict: 包含创建的文件列表
        """
        file_id = params.get("file_id", "")
        if not file_id:
            return {"success": False, "error": "缺少 file_id 参数"}

        try:
            session: AsyncSession = context["session"]
            workspace_id = context.get("workspace_id", "")

            # 1. 获取文件记录
            file_service = FileService(session)
            zip_record = await file_service.get_file(file_id)
            if not zip_record:
                return {"success": False, "error": "File not found"}

            # 2. 下载 zip 内容
            zip_bytes = await file_service.get_file_content(file_id)

            # 3. 解压所有文件
            storage = FileStorageService()
            created_files = []
            with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue

                    # 解析文件名（处理中文编码）
                    try:
                        entry_name = info.filename.encode("cp437").decode("utf-8")
                    except (UnicodeDecodeError, UnicodeEncodeError):
                        entry_name = info.filename

                    entry_bytes = zf.read(info)

                    # 上传到存储
                    entry_id = f"file_{uuid.uuid4().hex[:12]}"
                    key = await storage.upload_file(
                        workspace_id, entry_id, entry_name,
                        entry_bytes, "application/octet-stream",
                    )

                    # 创建数据库记录
                    record = WorkspaceFile(
                        id=entry_id,
                        workspace_id=workspace_id,
                        name=entry_name,
                        key=key,
                        mime_type="application/octet-stream",
                        size=len(entry_bytes),
                        metadata={
                            "type": "decompressed",
                            "source_zip_id": file_id,
                            "zip_path": info.filename,
                        },
                    )
                    session.add(record)
                    await session.flush()

                    created_files.append({
                        "id": record.id,
                        "name": record.name,
                        "size": record.size,
                    })

            return {
                "success": True,
                "file_count": len(created_files),
                "files": created_files,
            }
        except zipfile.BadZipFile:
            return {"success": False, "error": "无效的 zip 文件格式"}
        except Exception as e:
            logger.error("文件解压失败: file_id=%s error=%s", file_id, str(e)[:200])
            return {"success": False, "error": str(e)[:200]}


# ---------------------------------------------------------------------------
# Pydantic Input model, executor, and register function
# ---------------------------------------------------------------------------

class _FileDecompressInput(BaseModel):
    file_id: str = Field(description="zip 文件的 ID")


async def _file_decompress_executor(params: _FileDecompressInput, context: dict[str, Any]) -> dict[str, Any]:
    tool = FileDecompressTool()
    return await tool.execute(params.model_dump(), context)


def register_file_decompress_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_decompress",
        title="文件解压",
        description="解压 zip 归档文件，将所有内容文件提取并保存到当前工作区。返回创建的文件列表。",
        input_model=_FileDecompressInput,
        executor=_file_decompress_executor,
        category="file",
    ))
