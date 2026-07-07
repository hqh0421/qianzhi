"""文件内容提取工具 — 从文件中提取文本内容。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.libs.logging import get_logger

logger = get_logger("file_system.tools.file_get_content")


class FileGetContentTool:
    """从文件中提取文本内容，支持 PDF/DOCX/XLSX/PPTX/文本等格式。"""

    name: str = "file_get_content"
    description: str = (
        "从文件中提取文本内容。支持 PDF、DOCX、XLSX、PPTX 及纯文本格式。"
        "返回解析后的文本及解析元数据。"
    )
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
        """执行文件内容提取。

        Args:
            params: 工具参数，包含 file_id
            context: 执行上下文，包含 session 等

        Returns:
            dict: 包含 content 和 metadata 的结果字典
        """
        file_id = params.get("file_id", "")
        if not file_id:
            return {"success": False, "error": "缺少 file_id 参数"}

        try:
            session = context["session"]

            # 1. 从数据库获取文件记录
            file_service = FileService(session)
            file_record = await file_service.get_file(file_id)
            if not file_record:
                return {"success": False, "error": "File not found"}

            # 2. 下载文件字节内容
            content_bytes = await file_service.get_file_content(file_id)

            # 3. 调用 parse_file 提取文本
            from app.core.agent.tools.file.parser import parse_file

            result = await parse_file(
                content_bytes,
                filename=file_record.name,
                mime_type=file_record.mime_type or "",
            )

            if result.error:
                return {"success": False, "error": f"文件解析失败：{result.error}"}

            return {
                "success": True,
                "content": result.content,
                "metadata": result.metadata,
            }
        except Exception as e:
            logger.error("提取文件内容失败: file_id=%s error=%s", file_id, str(e)[:200])
            return {"success": False, "error": str(e)[:200]}


# ---------------------------------------------------------------------------
# Pydantic Input model, executor, and register function
# ---------------------------------------------------------------------------

class _FileGetContentInput(BaseModel):
    file_id: str = Field(description="文件 ID")


async def _file_get_content_executor(params: _FileGetContentInput, context: dict[str, Any]) -> dict[str, Any]:
    tool = FileGetContentTool()
    return await tool.execute(params.model_dump(), context)


def register_file_get_content_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_get_content",
        title="文件内容提取",
        description=(
            "从文件中提取文本内容。支持 PDF、DOCX、XLSX、PPTX 及纯文本格式。"
            "返回解析后的文本及解析元数据。"
        ),
        input_model=_FileGetContentInput,
        executor=_file_get_content_executor,
        category="file",
    ))
