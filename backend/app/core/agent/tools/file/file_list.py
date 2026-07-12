"""文件列表工具。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.libs.logging import get_logger

logger = get_logger("file_system.tools.file_list")


class _InputModel(BaseModel):
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")
    folder_id: str | None = Field(default=None, description="文件夹 ID（None 表示根目录）")
    search: str = Field(default="", description="搜索关键词（匹配文件名）")
    offset: int = Field(default=0, ge=0, description="偏移量")
    limit: int = Field(default=50, ge=1, le=200, description="每页数量")

    model_config = ConfigDict(populate_by_name=True)


async def _executor(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    workspace_id = payload.get("workspace_id")
    folder_id = payload.get("folder_id")
    search = payload.get("search", "")
    offset = payload.get("offset", 0)
    limit = payload.get("limit", 50)

    if not workspace_id:
        return AgentToolExecutionResult(ok=False, summary="缺少 workspace_id 参数")

    try:
        service = FileService(session)
        response = await service.list_files(workspace_id, folder_id, search, offset, limit)

        files = [
            {
                "id": f.id,
                "name": f.name,
                "size": f.size,
                "mime_type": f.mime_type,
                "folder_id": f.folder_id,
                "created_at": f.created_at.isoformat() if f.created_at else None,
                "updated_at": f.updated_at.isoformat() if f.updated_at else None,
            }
            for f in response.files
        ]

        summary = f"找到 {response.total} 个文件" if files else "没有找到文件"
        return AgentToolExecutionResult(
            ok=True,
            summary=summary,
            data={
                "files": files,
                "total": response.total,
            },
        )
    except Exception as exc:
        logger.error("文件列表查询失败: workspace=%s error=%s", workspace_id, str(exc)[:200])
        return AgentToolExecutionResult(ok=False, summary=f"文件列表查询失败：{str(exc)[:200]}", errors=[str(exc)])


def register_file_list_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_list",
        title="文件列表",
        description="列出工作区文件。可按文件夹过滤、按文件名搜索，支持分页。",
        input_model=_InputModel,
        executor=_executor,
        category="file",
    ))
