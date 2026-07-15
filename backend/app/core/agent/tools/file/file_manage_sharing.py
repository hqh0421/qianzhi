"""文件分享管理工具 - 生成文件的分享链接。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.core.file_system.storage import FileStorageService
from app.libs.logging import get_logger

logger = get_logger("file_system.tools.file_manage_sharing")


class _FileManageSharingInput(BaseModel):
    file_id: str = Field(description="文件 ID")
    expires_hours: int = Field(default=24, description="链接有效期（小时），默认为 24 小时")
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")

    model_config = ConfigDict(populate_by_name=True)


async def _file_manage_sharing_executor(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    """为文件生成带有效期的分享链接（presigned URL）。"""
    file_id = payload.get("file_id", "")
    workspace_id = payload.get("workspace_id") or payload.get("workspaceId")
    if not file_id:
        return AgentToolExecutionResult(ok=False, summary="缺少 file_id 参数")

    expires_hours = payload.get("expires_hours", 24)
    if not isinstance(expires_hours, int) or expires_hours <= 0:
        return AgentToolExecutionResult(ok=False, summary="expires_hours 必须是正整数")

    try:
        # 1. 获取文件记录
        file_service = FileService(session)
        file_record = await file_service.get_file(file_id, workspace_id)
        if not file_record:
            return AgentToolExecutionResult(ok=False, summary="文件不存在")

        # 2. 生成 presigned URL
        storage = FileStorageService()
        presigned_url = await storage.get_presigned_url(
            key=file_record.key,
            expires_hours=expires_hours,
        )

        return AgentToolExecutionResult(
            ok=True,
            summary=f"文件 {file_record.name} 分享链接生成成功",
            data={
                "url": presigned_url,
                "expires_hours": expires_hours,
            },
        )
    except Exception as e:
        logger.error("生成分享链接失败: file_id=%s error=%s", file_id, str(e)[:200])
        return AgentToolExecutionResult(
            ok=False,
            summary=f"生成分享链接失败：{str(e)[:200]}",
            errors=[str(e)[:200]],
        )


def register_file_manage_sharing_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_manage_sharing",
        title="文件分享管理",
        description="为文件生成一个可分享的下载链接（presigned URL），链接在指定时间内有效。",
        input_model=_FileManageSharingInput,
        executor=_file_manage_sharing_executor,
        category="file",
    ))
