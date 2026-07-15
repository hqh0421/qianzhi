"""文件内容提取工具 - 从文件中提取文本内容。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.libs.logging import get_logger

logger = get_logger("file_system.tools.file_get_content")


class _FileGetContentInput(BaseModel):
    file_id: str = Field(description="文件 ID")
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")

    model_config = ConfigDict(populate_by_name=True)


async def _file_get_content_executor(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    """从文件中提取文本内容，支持 PDF/DOCX/XLSX/PPTX/文本等格式。"""
    file_id = payload.get("file_id", "")
    workspace_id = payload.get("workspace_id") or payload.get("workspaceId")
    if not file_id:
        return AgentToolExecutionResult(ok=False, summary="缺少 file_id 参数")

    try:
        # 1. 从数据库获取文件记录
        file_service = FileService(session)
        file_record = await file_service.get_file(file_id, workspace_id)
        if not file_record:
            return AgentToolExecutionResult(ok=False, summary="文件不存在")

        # 2. 下载文件字节内容
        content_bytes = await file_service.get_file_content(file_id, workspace_id)

        # 3. 调用 parse_file 提取文本
        from app.core.agent.tools.file.parser import parse_file

        result = await parse_file(
            content_bytes,
            filename=file_record.name,
            mime_type=file_record.mime_type or "",
        )

        if result.error:
            return AgentToolExecutionResult(
                ok=False,
                summary=f"文件解析失败：{result.error}",
                errors=[result.error],
            )

        return AgentToolExecutionResult(
            ok=True,
            summary=f"提取文件 {file_record.name} 内容成功",
            data={
                "content": result.content,
                "metadata": result.metadata,
            },
        )
    except Exception as e:
        logger.error("提取文件内容失败: file_id=%s error=%s", file_id, str(e)[:200])
        return AgentToolExecutionResult(
            ok=False,
            summary=f"提取文件内容失败：{str(e)[:200]}",
            errors=[str(e)[:200]],
        )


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
