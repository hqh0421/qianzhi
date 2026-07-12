"""创建文件夹工具。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.libs.logging import get_logger

logger = get_logger("file_system.tools.file_create_folder")


class _InputModel(BaseModel):
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")
    name: str = Field(description="文件夹名称")
    parent_id: str | None = Field(default=None, description="父文件夹 ID（None 表示根目录）")

    model_config = ConfigDict(populate_by_name=True)


async def _executor(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    workspace_id = payload.get("workspace_id")
    name = payload.get("name", "").strip()
    parent_id = payload.get("parent_id")

    if not workspace_id:
        return AgentToolExecutionResult(ok=False, summary="缺少 workspace_id 参数")
    if not name:
        return AgentToolExecutionResult(ok=False, summary="缺少 name 参数")

    try:
        service = FileService(session)
        record = await service.create_folder(workspace_id, name, parent_id)
        return AgentToolExecutionResult(
            ok=True,
            summary=f"文件夹 {record.name} 已创建",
            data={
                "id": record.id,
                "name": record.name,
                "folder_id": record.folder_id,
                "created_at": record.created_at.isoformat() if record.created_at else None,
            },
        )
    except Exception as exc:
        logger.error("创建文件夹失败: name=%s error=%s", name, str(exc)[:200])
        return AgentToolExecutionResult(ok=False, summary=f"创建文件夹失败：{str(exc)[:200]}", errors=[str(exc)])


def register_file_create_folder_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_create_folder",
        title="创建文件夹",
        description="在工作区中创建文件夹。可指定父文件夹 ID，未指定时创建在根目录。",
        input_model=_InputModel,
        executor=_executor,
        category="file",
    ))
