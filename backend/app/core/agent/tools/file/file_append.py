"""文件追加工具 — 向现有文件追加内容。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.core.file_system.storage import FileStorageService
from app.libs.logging import get_logger

logger = get_logger("file_system.tools.file_append")


class FileAppendTool:
    """向现有文件追加文本内容，自动重新上传并更新数据库记录。"""

    name: str = "file_append"
    description: str = "向现有文件追加文本内容。会保留原有内容并在末尾追加新内容。"
    parameters: dict = {
        "type": "object",
        "properties": {
            "file_id": {
                "type": "string",
                "description": "目标文件 ID",
            },
            "content": {
                "type": "string",
                "description": "要追加的文本内容",
            },
        },
        "required": ["file_id", "content"],
    }

    async def execute(self, params: dict, context: dict) -> dict:
        """执行文件追加。

        Args:
            params: 工具参数，包含 file_id 和 content
            context: 执行上下文，包含 session 等

        Returns:
            dict: 更新后的文件元数据
        """
        file_id = params.get("file_id", "")
        content = params.get("content", "")
        if not file_id:
            return {"success": False, "error": "缺少 file_id 参数"}
        if not content:
            return {"success": False, "error": "缺少 content 参数"}

        try:
            session = context["session"]
            workspace_id = context.get("workspace_id", "")

            # 1. 获取文件记录
            file_service = FileService(session)
            file_record = await file_service.get_file(file_id)
            if not file_record:
                return {"success": False, "error": "File not found"}

            # 2. 下载已有内容
            existing_bytes = await file_service.get_file_content(file_id)

            # 3. 追加新内容
            append_bytes = content.encode("utf-8")
            new_bytes = existing_bytes + append_bytes

            # 4. 重新上传（覆盖已有存储对象）
            storage = FileStorageService()
            await storage.upload_file(
                workspace_id,
                file_record.id,
                file_record.name,
                new_bytes,
                file_record.mime_type,
            )

            # 5. 更新数据库中的文件大小
            file_record.size = len(new_bytes)
            await session.flush()

            return {
                "success": True,
                "id": file_record.id,
                "name": file_record.name,
                "size": file_record.size,
                "mime_type": file_record.mime_type,
                "created_at": str(file_record.created_at),
                "metadata": file_record.metadata or {},
            }
        except Exception as e:
            logger.error("追加文件内容失败: file_id=%s error=%s", file_id, str(e)[:200])
            return {"success": False, "error": str(e)[:200]}


# ---------------------------------------------------------------------------
# Pydantic Input model, executor, and register function
# ---------------------------------------------------------------------------

class _FileAppendInput(BaseModel):
    file_id: str = Field(description="目标文件 ID")
    content: str = Field(description="要追加的文本内容")


async def _file_append_executor(params: _FileAppendInput, context: dict[str, Any]) -> dict[str, Any]:
    tool = FileAppendTool()
    return await tool.execute(params.model_dump(), context)


def register_file_append_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_append",
        title="文件追加",
        description="向现有文件追加文本内容。会保留原有内容并在末尾追加新内容。",
        input_model=_FileAppendInput,
        executor=_file_append_executor,
        category="file",
    ))
