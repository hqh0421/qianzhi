"""文件移动工具。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.libs.logging import get_logger

logger = get_logger("file_system.tools.file_move")


class _InputModel(BaseModel):
    file_id: str = Field(description="目标文件 ID")
    folder_id: str | None = Field(default=None, description="目标文件夹 ID（None 表示移动到根目录）")
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")

    model_config = ConfigDict(populate_by_name=True)


async def _executor(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    file_id = payload.get("file_id", "").strip()
    folder_id = payload.get("folder_id")
    workspace_id = payload.get("workspace_id") or payload.get("workspaceId")

    if not file_id:
        return AgentToolExecutionResult(ok=False, summary="缺少 file_id 参数")

    try:
        service = FileService(session)
        record = await service.move_file(file_id, folder_id, workspace_id)
        return AgentToolExecutionResult(
            ok=True,
            summary="文件已移动",
            data={
                "id": record.id,
                "name": record.name,
                "folder_id": record.folder_id,
                "updated_at": record.updated_at.isoformat() if record.updated_at else None,
            },
        )
    except Exception as exc:
        logger.error("文件移动失败: file_id=%s error=%s", file_id, str(exc)[:200])
        return AgentToolExecutionResult(ok=False, summary=f"文件移动失败：{str(exc)[:200]}", errors=[str(exc)])


def register_file_move_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_move",
        title="文件移动",
        description="移动文件到指定文件夹。folder_id 为 None 时移动到根目录。",
        input_model=_InputModel,
        executor=_executor,
        category="file",
    ))
