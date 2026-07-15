"""文件删除工具。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.libs.logging import get_logger

logger = get_logger("file_system.tools.file_delete")


class _InputModel(BaseModel):
    file_id: str = Field(description="目标文件 ID")
    permanent: bool = Field(default=False, description="是否永久删除（True 永久删除，False 软删除）")
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")

    model_config = ConfigDict(populate_by_name=True)


async def _executor(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    file_id = payload.get("file_id", "").strip()
    permanent = payload.get("permanent", False)
    workspace_id = payload.get("workspace_id") or payload.get("workspaceId")

    if not file_id:
        return AgentToolExecutionResult(ok=False, summary="缺少 file_id 参数")

    try:
        service = FileService(session)
        record = await service.get_file(file_id, workspace_id)
        file_name = record.name if record else ""

        if permanent:
            await service.permanent_delete_file(file_id, workspace_id)
        else:
            await service.delete_file(file_id, workspace_id)

        action = "永久删除" if permanent else "删除"
        return AgentToolExecutionResult(
            ok=True,
            summary=f"文件已{action}",
            data={
                "id": file_id,
                "name": file_name,
                "deleted": True,
                "permanent": permanent,
            },
        )
    except Exception as exc:
        logger.error("文件删除失败: file_id=%s error=%s", file_id, str(exc)[:200])
        return AgentToolExecutionResult(ok=False, summary=f"文件删除失败：{str(exc)[:200]}", errors=[str(exc)])


def register_file_delete_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_delete",
        title="文件删除",
        description="删除指定文件。默认软删除（可恢复），设置 permanent=true 则永久删除。",
        input_model=_InputModel,
        executor=_executor,
        category="file",
    ))
