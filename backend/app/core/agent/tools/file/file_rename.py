"""文件重命名工具。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.libs.logging import get_logger

logger = get_logger("file_system.tools.file_rename")


class _InputModel(BaseModel):
    file_id: str = Field(description="目标文件 ID")
    new_name: str = Field(description="新文件名")
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")

    model_config = ConfigDict(populate_by_name=True)


async def _executor(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    file_id = payload.get("file_id", "").strip()
    new_name = payload.get("new_name", "").strip()
    workspace_id = payload.get("workspace_id") or payload.get("workspaceId")

    if not file_id:
        return AgentToolExecutionResult(ok=False, summary="缺少 file_id 参数")
    if not new_name:
        return AgentToolExecutionResult(ok=False, summary="缺少 new_name 参数")

    try:
        service = FileService(session)
        record = await service.rename_file(file_id, new_name, workspace_id)
        return AgentToolExecutionResult(
            ok=True,
            summary=f"文件已重命名为 {record.name}",
            data={
                "id": record.id,
                "name": record.name,
                "size": record.size,
                "mime_type": record.mime_type,
                "updated_at": record.updated_at.isoformat() if record.updated_at else None,
            },
        )
    except Exception as exc:
        logger.error("文件重命名失败: file_id=%s error=%s", file_id, str(exc)[:200])
        return AgentToolExecutionResult(ok=False, summary=f"文件重命名失败：{str(exc)[:200]}", errors=[str(exc)])


def register_file_rename_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_rename",
        title="文件重命名",
        description="重命名指定文件。需要提供文件 ID 和新文件名。",
        input_model=_InputModel,
        executor=_executor,
        category="file",
    ))
