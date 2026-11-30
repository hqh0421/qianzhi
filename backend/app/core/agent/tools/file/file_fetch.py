"""文件拉取工具 - 从外部 URL 下载文件并保存到工作区。"""

from __future__ import annotations

import mimetypes
import uuid
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.file._ownership import actor_file_ownership
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.storage import FileStorageService
from app.libs.logging import get_logger
from app.models.workspace_file import WorkspaceFile

logger = get_logger("file_system.tools.file_fetch")


class _FileFetchInput(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    url: str = Field(description="要下载的文件 URL")
    name: str | None = Field(default=None, description="文件名（可选，未指定时从 URL 推断）")
    headers: dict[str, str] | None = Field(default=None, description="自定义 HTTP 请求头（如 Authorization）")
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")


async def _file_fetch_executor(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    """从外部 URL 下载文件，保存到工作区存储并创建数据库记录。"""
    url = payload.get("url", "").strip()
    if not url:
        return AgentToolExecutionResult(ok=False, summary="缺少 url 参数")

    try:
        workspace_id = payload.get("workspace_id", "")
        headers = payload.get("headers")

        # 1. 使用 httpx 下载文件
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()

            file_bytes = response.content
            content_type = response.headers.get("content-type", "")

        # 2. 推断文件名
        name = (payload.get("name") or "").strip()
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
    **actor_file_ownership(),
        )
        session.add(record)
        await session.flush()

        return AgentToolExecutionResult(
            ok=True,
            summary=f"文件 {name} 下载成功",
            data={
                "id": record.id,
                "name": record.name,
                "size": record.size,
                "mime_type": record.mime_type,
                "created_at": str(record.created_at),
                "updated_at": str(record.updated_at),
                "metadata": record.metadata or {},
            },
        )
    except httpx.HTTPStatusError as e:
        logger.error("文件下载失败: url=%s status=%s", url, e.response.status_code)
        return AgentToolExecutionResult(
            ok=False,
            summary=f"文件下载失败（HTTP {e.response.status_code}）：{url}",
            errors=[f"HTTP {e.response.status_code}"],
        )
    except Exception as e:
        logger.error("文件拉取失败: url=%s error=%s", url, str(e)[:200])
        return AgentToolExecutionResult(
            ok=False,
            summary=f"文件拉取失败：{str(e)[:200]}",
            errors=[str(e)[:200]],
        )


def register_file_fetch_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_fetch",
        title="文件拉取",
        description="从外部 URL 下载文件并保存到当前工作区。可选指定文件名，未指定时自动从 URL 推断。",
        input_model=_FileFetchInput,
        executor=_file_fetch_executor,
        category="file",
    ))
