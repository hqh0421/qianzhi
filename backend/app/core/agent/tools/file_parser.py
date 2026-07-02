"""文件解析工具。

供 Agent 调用，解析文件内容。
"""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult
from app.libs.logging import get_logger

logger = get_logger("agent.tools.file_parser")


class FileParserInput(BaseModel):
    file_url: str = Field(..., alias="fileUrl", description="文件 URL 地址")


async def _file_parser(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    """执行文件解析。"""
    file_url = payload.get("file_url", "").strip()

    if not file_url:
        return AgentToolExecutionResult(ok=False, summary="缺少 file_url 参数")

    try:
        # 检查是否是 MinIO URL，如果是则生成 presigned URL
        from app.services.object_storage_service import ObjectStorageService

        storage_service = ObjectStorageService()
        if storage_service.is_minio_url(file_url):
            object_name = storage_service.extract_object_name_from_url(file_url)
            if object_name:
                file_url = storage_service.generate_presigned_url(object_name)

        # 下载文件
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(file_url)
            response.raise_for_status()

            buffer = response.content
            filename = file_url.rsplit("/", 1)[-1].split("?")[0] if "/" in file_url else "file"
            mime_type = response.headers.get("content-type", "")

        # 解析文件
        from app.core.file_parsers import parse_file

        result = await parse_file(buffer, filename=filename, mime_type=mime_type)

        if result.error:
            return AgentToolExecutionResult(ok=False, summary=f"文件解析失败：{result.error}")

        # 构建返回结果
        content = result.content
        metadata = result.metadata

        # 限制返回长度
        max_length = 4000
        if len(content) > max_length:
            content = content[:max_length] + f"\n\n...（内容已截断，总长度：{len(result.content)} 字符）"

        # 格式化输出
        output_parts = [
            f"文件名：{metadata.get('filename', filename)}",
            f"解析器：{metadata.get('parser', 'unknown')}",
            f"字符数：{metadata.get('total_chars', len(content))}",
        ]

        if metadata.get("page_count"):
            output_parts.append(f"页数：{metadata['page_count']}")
        if metadata.get("sheet_count"):
            output_parts.append(f"工作表数：{metadata['sheet_count']}")
        if metadata.get("slide_count"):
            output_parts.append(f"幻灯片数：{metadata['slide_count']}")

        output = "\n".join(output_parts) + f"\n\n--- 内容预览 ---\n\n{content}"

        return AgentToolExecutionResult(
            ok=True,
            summary=f"文件解析成功：{filename}",
            data={
                "content": content,
                "metadata": metadata,
                "filename": metadata.get("filename", filename),
            },
        )

    except httpx.HTTPStatusError as e:
        return AgentToolExecutionResult(ok=False, summary=f"文件下载失败（HTTP {e.response.status_code}）：{file_url}")
    except Exception as e:
        logger.error("文件解析失败: url=%s error=%s", file_url, str(e)[:200])
        return AgentToolExecutionResult(ok=False, summary=f"文件解析失败：{str(e)[:200]}")


def register_file_parser_tools(registry) -> None:
    """注册文件解析工具到 Agent 工具注册表。"""
    registry.register(
        AgentToolDefinition(
            name="file_parser",
            title="文件解析",
            description="解析文件内容，支持 PDF、DOCX、XLSX、PPTX 及文本格式。输入文件 URL，返回文本内容和元数据。",
            category="tools",
            input_model=FileParserInput,
            executor=_file_parser,
        )
    )
