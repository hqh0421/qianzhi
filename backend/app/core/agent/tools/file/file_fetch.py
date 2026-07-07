"""文件拉取工具 — 从外部 URL 下载文件并保存到工作区。"""

from __future__ import annotations

import mimetypes
import uuid

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from typing import Any

from pydantic import BaseModel, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.storage import FileStorageService
from app.libs.logging import get_logger
from app.models.workspace_file import WorkspaceFile

logger = get_logger("file_system.tools.file_fetch")


class FileFetchTool:
    """从外部 URL 下载文件，保存到工作区存储并创建数据库记录。"""

    name: str = "file_fetch"
    description: str = "从外部 URL 下载文件并保存到当前工作区。可选指定文件名，未指定时自动从 URL 推断。"
    parameters: dict = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "要下载的文件 URL",
            },
            "name": {
                "type": "string",
                "description": "文件名（可选，未指定时从 URL 推断）",
            },
        },
        "required": ["url"],
    }

    async def execute(self, params: dict, context: dict) -> dict:
        """执行文件下载与保存。

        Args:
            params: 工具参数，包含 url 和可选的 name
            context: 执行上下文，包含 session、workspace_id 等

        Returns:
            dict: 新创建文件的元数据
        """
        url = params.get("url", "").strip()
        if not url:
            return {"success": False, "error": "缺少 url 参数"}

        try:
            session: AsyncSession = context["session"]
            workspace_id = context.get("workspace_id", "")

            # 1. 使用 httpx 下载文件
            async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
                response = await client.get(url)
                response.raise_for_status()

                file_bytes = response.content
                content_type = response.headers.get("content-type", "")

            # 2. 推断文件名
            name = params.get("name", "").strip()
            if not name:
                path_part = url.split("?")[0].rstrip("/")
                name = path_part.rsplit("/", 1)[-1] if "/" in path_part else "downloaded_file"
                if "." not in name and content_type:
                    ext = mimetypes.guess_extension(content_type.split(";")[0].strip())
                    if ext:
                        name += ext

            # 3. 检测 MIME 类型
            mime_type = content_type.split(";")[0].strip() if content_type else ""
            if not mime_type:
                mime_type, _ = mimetypes.guess_type(name)
            if not mime_type:
                mime_type = "application/octet-stream"

            # 4. 生成 file_id 并上传到存储
            file_id = f"file_{uuid.uuid4().hex[:12]}"
            storage = FileStorageService()
            key = await storage.upload_file(workspace_id, file_id, name, file_bytes, mime_type)

            # 5. 创建数据库记录
            record = WorkspaceFile(
                id=file_id,
                workspace_id=workspace_id,
                name=name,
                key=key,
                mime_type=mime_type,
                size=len(file_bytes),
                metadata={"source_url": url},
            )
            session.add(record)
            await session.flush()

            return {
                "success": True,
                "id": record.id,
                "name": record.name,
                "size": record.size,
                "mime_type": record.mime_type,
                "created_at": str(record.created_at),
                "updated_at": str(record.updated_at),
                "metadata": record.metadata or {},
            }
        except httpx.HTTPStatusError as e:
            logger.error("文件下载失败: url=%s status=%s", url, e.response.status_code)
            return {"success": False, "error": f"文件下载失败（HTTP {e.response.status_code}）：{url}"}
        except Exception as e:
            logger.error("文件拉取失败: url=%s error=%s", url, str(e)[:200])
            return {"success": False, "error": str(e)[:200]}


# ---------------------------------------------------------------------------
# Pydantic Input model, executor, and register function
# ---------------------------------------------------------------------------

class _FileFetchInput(BaseModel):
    url: str = Field(description="要下载的文件 URL")
    name: str | None = Field(default=None, description="文件名（可选，未指定时从 URL 推断）")


async def _file_fetch_executor(params: _FileFetchInput, context: dict[str, Any]) -> dict[str, Any]:
    tool = FileFetchTool()
    return await tool.execute(params.model_dump(), context)


def register_file_fetch_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_fetch",
        title="文件拉取",
        description="从外部 URL 下载文件并保存到当前工作区。可选指定文件名，未指定时自动从 URL 推断。",
        input_model=_FileFetchInput,
        executor=_file_fetch_executor,
        category="file",
    ))
