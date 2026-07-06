"""文件读取工具 — 读取文件元数据。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.libs.logging import get_logger

logger = get_logger("file_system.tools.file_read")


class FileReadTool:
    """读取文件元数据，返回文件的基本信息。"""

    name: str = "file_read"
    description: str = "读取文件元数据，包括文件 ID、名称、大小、MIME 类型、创建时间、更新时间及自定义元数据。"
    parameters: dict = {
        "type": "object",
        "properties": {
            "file_id": {
                "type": "string",
                "description": "文件 ID",
            },
        },
        "required": ["file_id"],
    }

    async def execute(self, params: dict, context: dict) -> dict:
        """执行文件元数据读取。

        Args:
            params: 工具参数，包含 file_id
            context: 执行上下文，包含 session 等

        Returns:
            dict: 文件元数据字典
        """
        file_id = params.get("file_id", "")
        if not file_id:
            return {"success": False, "error": "缺少 file_id 参数"}

        try:
            session = context["session"]

            service = FileService(session)
            file_record = await service.get_file(file_id)

            if not file_record:
                return {"success": False, "error": "File not found"}

            return {
                "success": True,
                "id": file_record.id,
                "name": file_record.name,
                "size": file_record.size,
                "mime_type": file_record.mime_type,
                "created_at": str(file_record.created_at),
                "updated_at": str(file_record.updated_at),
                "metadata": file_record.metadata or {},
            }
        except Exception as e:
            logger.error("读取文件元数据失败: file_id=%s error=%s", file_id, str(e)[:200])
            return {"success": False, "error": str(e)[:200]}


# ---------------------------------------------------------------------------
# Pydantic Input model, executor, and register function
# ---------------------------------------------------------------------------

class _FileReadInput(BaseModel):
    file_id: str = Field(description="文件 ID")


async def _file_read_executor(params: _FileReadInput, context: dict[str, Any]) -> dict[str, Any]:
    tool = FileReadTool()
    return await tool.execute(params.model_dump(), context)


def register_file_read_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_read",
        title="文件读取",
        description="读取文件元数据，包括文件 ID、名称、大小、MIME 类型、创建时间、更新时间及自定义元数据。",
        input_model=_FileReadInput,
        executor=_file_read_executor,
        category="file",
    ))
