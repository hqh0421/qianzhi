"""文件写入工具 — 创建新文件并保存内容。"""

from __future__ import annotations

import mimetypes
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from typing import Any

from pydantic import BaseModel, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.storage import FileStorageService
from app.libs.logging import get_logger
from app.models.workspace_file import WorkspaceFile

logger = get_logger("file_system.tools.file_write")


class FileWriteTool:
    """创建新文件，将文本内容保存到工作区存储。"""

    name: str = "file_write"
    description: str = "创建新文件并写入文本内容。可指定文件夹 ID，未指定时保存到根目录。"
    parameters: dict = {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "文件名（如 report.txt、data.json）",
            },
            "content": {
                "type": "string",
                "description": "文件文本内容",
            },
            "folder_id": {
                "type": "string",
                "description": "父文件夹 ID（可选，未指定时保存到根目录）",
            },
        },
        "required": ["name", "content"],
    }

    async def execute(self, params: dict, context: dict) -> dict:
        """执行文件创建。

        Args:
            params: 工具参数，包含 name、content 和可选的 folder_id
            context: 执行上下文，包含 session、workspace_id 等

        Returns:
            dict: 新创建文件的元数据
        """
        name = params.get("name", "").strip()
        content = params.get("content", "")
        if not name:
            return {"success": False, "error": "缺少 name 参数"}
        if not content:
            return {"success": False, "error": "缺少 content 参数"}

        try:
            session: AsyncSession = context["session"]
            workspace_id = context.get("workspace_id", "")
            folder_id = params.get("folder_id")

            # 编码内容为字节
            content_bytes = content.encode("utf-8")

            # 推断 MIME 类型
            mime_type, _ = mimetypes.guess_type(name)
            if not mime_type:
                mime_type = "text/plain"

            # 生成 file_id 并上传到存储
            file_id = f"file_{uuid.uuid4().hex[:12]}"
            storage = FileStorageService()
            key = await storage.upload_file(workspace_id, file_id, name, content_bytes, mime_type)

            # 创建数据库记录
            record = WorkspaceFile(
                id=file_id,
                workspace_id=workspace_id,
                name=name,
                key=key,
                mime_type=mime_type,
                size=len(content_bytes),
                folder_id=folder_id,
                metadata={"content_length": len(content)},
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
                "updated_at": str(record.updated_at),
                "metadata": record.metadata or {},
            }
        except Exception as e:
            logger.error("创建文件失败: name=%s error=%s", name, str(e)[:200])
            return {"success": False, "error": str(e)[:200]}


# ---------------------------------------------------------------------------
# Pydantic Input model, executor, and register function
# ---------------------------------------------------------------------------

class _FileWriteInput(BaseModel):
    name: str = Field(description="文件名（如 report.txt、data.json）")
    content: str = Field(description="文件文本内容")
    folder_id: str | None = Field(default=None, description="父文件夹 ID（可选，未指定时保存到根目录）")


async def _file_write_executor(params: _FileWriteInput, context: dict[str, Any]) -> dict[str, Any]:
    tool = FileWriteTool()
    return await tool.execute(params.model_dump(), context)


def register_file_write_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_write",
        title="文件写入",
        description="创建新文件并写入文本内容。可指定文件夹 ID，未指定时保存到根目录。",
        input_model=_FileWriteInput,
        executor=_file_write_executor,
        category="file",
    ))
