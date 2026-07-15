"""文件追加工具 - 向现有文件追加内容。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.core.file_system.storage import FileStorageService
from app.libs.logging import get_logger

logger = get_logger("file_system.tools.file_append")


class _FileAppendInput(BaseModel):
    file_id: str = Field(description="目标文件 ID")
    content: str = Field(description="要追加的文本内容")
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")

    model_config = ConfigDict(populate_by_name=True)


async def _file_append_executor(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    """向现有文件追加文本内容，自动重新上传并更新数据库记录。"""
    file_id = payload.get("file_id", "")
    content = payload.get("content", "")
    workspace_id = payload.get("workspace_id") or payload.get("workspaceId")
    if not file_id:
        return AgentToolExecutionResult(ok=False, summary="缺少 file_id 参数")
    if not content:
        return AgentToolExecutionResult(ok=False, summary="缺少 content 参数")

    try:
        # 1. 获取文件记录
        file_service = FileService(session)
        file_record = await file_service.get_file(file_id, workspace_id)
        if not file_record:
            return AgentToolExecutionResult(ok=False, summary="文件不存在")

        # 2. 下载已有内容
        existing_bytes = await file_service.get_file_content(file_id, workspace_id)

        # 3. 追加新内容
        append_bytes = content.encode("utf-8")
        new_bytes = existing_bytes + append_bytes

        # 4. 重新上传（覆盖已有存储对象）
        storage = FileStorageService()
        await storage.upload_file(
            file_record.workspace_id,
            file_record.id,
            file_record.name,
            new_bytes,
            file_record.mime_type,
        )

        # 5. 更新数据库中的文件大小
        file_record.size = len(new_bytes)
        await session.flush()

        return AgentToolExecutionResult(
            ok=True,
            summary=f"向文件 {file_record.name} 追加内容成功",
            data={
                "id": file_record.id,
                "name": file_record.name,
                "size": file_record.size,
                "mime_type": file_record.mime_type,
                "created_at": str(file_record.created_at),
                "metadata": file_record.metadata or {},
            },
        )
    except Exception as e:
        logger.error("追加文件内容失败: file_id=%s error=%s", file_id, str(e)[:200])
        return AgentToolExecutionResult(
            ok=False,
            summary=f"追加文件内容失败：{str(e)[:200]}",
            errors=[str(e)[:200]],
        )


def register_file_append_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_append",
        title="文件追加",
        description="向现有文件追加文本内容。会保留原有内容并在末尾追加新内容。",
        input_model=_FileAppendInput,
        executor=_file_append_executor,
        category="file",
    ))
