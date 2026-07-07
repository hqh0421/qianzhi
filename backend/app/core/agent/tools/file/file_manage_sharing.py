"""文件分享管理工具 — 生成文件的分享链接。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.core.file_system.storage import FileStorageService
from app.libs.logging import get_logger

logger = get_logger("file_system.tools.file_manage_sharing")


class FileManageSharingTool:
    """为文件生成带有效期的分享链接（presigned URL）。"""

    name: str = "file_manage_sharing"
    description: str = "为文件生成一个可分享的下载链接（presigned URL），链接在指定时间内有效。"
    parameters: dict = {
        "type": "object",
        "properties": {
            "file_id": {
                "type": "string",
                "description": "文件 ID",
            },
            "expires_hours": {
                "type": "integer",
                "description": "链接有效期（小时），默认为 24 小时",
                "default": 24,
            },
        },
        "required": ["file_id"],
    }

    async def execute(self, params: dict, context: dict) -> dict:
        """生成文件分享链接。

        Args:
            params: 工具参数，包含 file_id 和可选的 expires_hours
            context: 执行上下文，包含 session 等

        Returns:
            dict: 包含 presigned URL 和过期时间
        """
        file_id = params.get("file_id", "")
        if not file_id:
            return {"success": False, "error": "缺少 file_id 参数"}

        expires_hours = params.get("expires_hours", 24)
        if not isinstance(expires_hours, int) or expires_hours <= 0:
            return {"success": False, "error": "expires_hours 必须是正整数"}

        try:
            session = context["session"]

            # 1. 获取文件记录
            file_service = FileService(session)
            file_record = await file_service.get_file(file_id)
            if not file_record:
                return {"success": False, "error": "File not found"}

            # 2. 生成 presigned URL
            storage = FileStorageService()
            presigned_url = await storage.get_presigned_url(
                key=file_record.key,
                expires_hours=expires_hours,
            )

            return {
                "success": True,
                "url": presigned_url,
                "expires_hours": expires_hours,
            }
        except Exception as e:
            logger.error("生成分享链接失败: file_id=%s error=%s", file_id, str(e)[:200])
            return {"success": False, "error": str(e)[:200]}


# ---------------------------------------------------------------------------
# Pydantic Input model, executor, and register function
# ---------------------------------------------------------------------------

class _FileManageSharingInput(BaseModel):
    file_id: str = Field(description="文件 ID")
    expires_hours: int = Field(default=24, description="链接有效期（小时），默认为 24 小时")


async def _file_manage_sharing_executor(params: _FileManageSharingInput, context: dict[str, Any]) -> dict[str, Any]:
    tool = FileManageSharingTool()
    return await tool.execute(params.model_dump(), context)


def register_file_manage_sharing_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_manage_sharing",
        title="文件分享管理",
        description="为文件生成一个可分享的下载链接（presigned URL），链接在指定时间内有效。",
        input_model=_FileManageSharingInput,
        executor=_file_manage_sharing_executor,
        category="file",
    ))
