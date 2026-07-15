"""文件读取工具 - 读取文件元数据。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.libs.logging import get_logger

logger = get_logger("file_system.tools.file_read")


class _FileReadInput(BaseModel):
    file_id: str = Field(description="文件 ID")
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")

    model_config = ConfigDict(populate_by_name=True)


async def _file_read_executor(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    """读取文件元数据，返回文件的基本信息。"""
    file_id = payload.get("file_id", "")
    workspace_id = payload.get("workspace_id") or payload.get("workspaceId")
    if not file_id:
        return AgentToolExecutionResult(ok=False, summary="缺少 file_id 参数")

    try:
        service = FileService(session)
        file_record = await service.get_file(file_id, workspace_id)

        if not file_record:
            return AgentToolExecutionResult(ok=False, summary="文件不存在")

        return AgentToolExecutionResult(
            ok=True,
            summary=f"读取文件 {file_record.name} 元数据成功",
            data={
                "id": file_record.id,
                "name": file_record.name,
                "size": file_record.size,
                "mime_type": file_record.mime_type,
                "created_at": str(file_record.created_at),
                "updated_at": str(file_record.updated_at),
                "metadata": file_record.metadata or {},
            },
        )
    except Exception as e:
        logger.error("读取文件元数据失败: file_id=%s error=%s", file_id, str(e)[:200])
        return AgentToolExecutionResult(
            ok=False,
            summary=f"读取文件元数据失败：{str(e)[:200]}",
            errors=[str(e)[:200]],
        )


def register_file_read_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_read",
        title="文件读取",
        description="读取文件元数据，包括文件 ID、名称、大小、MIME 类型、创建时间、更新时间及自定义元数据。",
        input_model=_FileReadInput,
        executor=_file_read_executor,
        category="file",
    ))
