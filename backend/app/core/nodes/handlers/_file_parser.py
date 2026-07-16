"""File Parser 文件解析节点处理器。

对齐 Sim 的 file_parser block，支持解析 PDF、DOCX、XLSX、PPTX 及文本格式。
"""

from __future__ import annotations

import httpx

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import render_template
from app.libs.logging import get_logger

logger = get_logger("nodes.file_parser")


class FileParserNodeHandler(BaseNodeHandler):
    node_type = "file_parser"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        node_id = context.node.get("id", "unknown")
        node_title = context.node.get("title", "文件解析")
        config = self.config(context)

        logger.info("[file_parser] 节点开始执行: node_id=%s title=%s", node_id, node_title)

        # 获取文件 URL
        file_url = (config.get("fileUrl") or "").strip()
        logger.info("[file_parser] 从 config 获取 fileUrl: raw=%r", file_url)

        if not file_url:
            # 尝试从上游获取
            file_url = self.upstream(context)
            logger.info("[file_parser] 从上游获取 fileUrl: raw=%r", file_url)

        if not file_url:
            logger.warning("[file_parser] 未提供文件 URL，config keys=%s", list(config.keys()))
            return NodeExecutionResult(
                status="failed",
                output=f"{node_title}：未提供文件 URL。",
                error="Missing file URL",
            )

        # 渲染模板变量
        file_url = render_template(file_url, context.user_input, context.step_outputs, context.variables)
        logger.info("[file_parser] 模板渲染后 fileUrl: %s", file_url[:200] if file_url else "empty")

        try:
            from app.core.agent.tools.file.parser import parse_file
            from app.services.object_storage_service import ObjectStorageService, object_belongs_to_workspace

            storage_service = ObjectStorageService()
            is_minio = storage_service.is_minio_url(file_url)
            logger.info("[file_parser] MinIO URL 检测: is_minio=%s url=%s", is_minio, file_url[:200])

            if is_minio:
                object_name = storage_service.extract_object_name_from_url(file_url)
                logger.info("[file_parser] 提取 MinIO 对象名: object_name=%s", object_name)
                if not object_name:
                    return NodeExecutionResult(
                        status="failed",
                        output=f"{node_title}：无法从 URL 中提取 MinIO 对象名。",
                        error=f"Invalid minio URL: {file_url}",
                    )
                if not object_belongs_to_workspace(object_name, context.workspace_id):
                    return NodeExecutionResult(
                        status="failed",
                        output=f"{node_title}：文件不属于当前工作区。",
                        error="Cross-workspace MinIO object access denied",
                    )
                # 直接从 MinIO 下载
                logger.info("[file_parser] 从 MinIO 直接下载: object_name=%s", object_name)
                buffer, _ = await storage_service.download_bytes(object_name)
                filename = object_name.rsplit("/", 1)[-1] if "/" in object_name else object_name
                mime_type = ""
                logger.info("[file_parser] MinIO 下载完成: filename=%s buffer_size=%d", filename, len(buffer))
            else:
                # 普通 HTTP URL 下载
                logger.info("[file_parser] 开始 HTTP 下载: url=%s", file_url[:200])
                async with httpx.AsyncClient(timeout=60.0) as client:
                    response = await client.get(file_url)
                    logger.info("[file_parser] HTTP 下载响应: status=%d content_length=%d", response.status_code, len(response.content))
                    response.raise_for_status()

                    buffer = response.content
                    filename = file_url.rsplit("/", 1)[-1].split("?")[0] if "/" in file_url else "file"
                    mime_type = response.headers.get("content-type", "")
                    logger.info("[file_parser] HTTP 下载完成: filename=%s mime_type=%s buffer_size=%d", filename, mime_type, len(buffer))

            # 解析文件
            logger.info("[file_parser] 开始解析文件: filename=%s mime_type=%s", filename, mime_type)
            result = await parse_file(buffer, filename=filename, mime_type=mime_type)
            logger.info("[file_parser] 解析完成: has_error=%s content_length=%d metadata_keys=%s",
                        result.error is not None, len(result.content), list(result.metadata.keys()))

            if result.error:
                logger.warning("[file_parser] 解析返回错误: error=%s", result.error)
                return NodeExecutionResult(
                    status="failed",
                    output=f"{node_title}：文件解析失败。",
                    error=result.error,
                )

            # 构建输出
            content = result.content
            metadata = result.metadata

            output_text = f"{node_title}：文件解析成功。\n\n{content[:2000]}{'...' if len(content) > 2000 else ''}"

            logger.info("[file_parser] 节点执行成功: node_id=%s output_length=%d", node_id, len(output_text))

            return NodeExecutionResult(
                status="succeeded",
                output=output_text,
                inputs={"fileUrl": file_url},
                outputs={
                    "content": content,
                    "metadata": metadata,
                    "filename": metadata.get("filename", filename),
                    "totalChars": metadata.get("total_chars", len(content)),
                },
            )

        except httpx.HTTPStatusError as e:
            logger.error("[file_parser] HTTP 下载失败: status=%d url=%s error=%s", e.response.status_code, file_url[:200], str(e)[:200])
            return NodeExecutionResult(
                status="failed",
                output=f"{node_title}：文件下载失败（HTTP {e.response.status_code}）。",
                error=str(e),
            )
        except Exception as e:
            import traceback
            logger.error("[file_parser] 节点执行异常: node_id=%s error=%s\n%s", node_id, str(e)[:200], traceback.format_exc())
            return NodeExecutionResult(
                status="failed",
                output=f"{node_title}：文件解析失败。",
                error=str(e)[:500],
            )
