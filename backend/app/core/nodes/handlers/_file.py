"""File 文件节点处理器。

对齐 Sim 的 file block，完整复用 core/agent/tools/file/ 中全部 8 个工具的执行逻辑。
操作：read / get_content / write / append / fetch / compress / decompress / sharing
"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import render_template
from app.libs.logging import get_logger

logger = get_logger("nodes.file")


class FileNodeHandler(BaseNodeHandler):
    node_type = "file"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        node_id = context.node.get("id", "unknown")
        node_title = context.node.get("title", "文件操作")
        config = self.config(context)

        logger.info("[file] 节点开始执行: node_id=%s title=%s", node_id, node_title)

        operation = config.get("operation", "read")
        file_id = (config.get("fileId") or "").strip()
        content = (config.get("content") or "").strip()
        file_url = (config.get("url") or "").strip()
        file_ids_raw = (config.get("fileIds") or "").strip()
        file_name = (config.get("name") or "").strip()
        expires_hours = config.get("expiresHours", 24)

        # 模板渲染：所有字符串字段都支持上游节点引用
        if file_id:
            file_id = render_template(file_id, context.user_input, context.step_outputs, context.variables)
        if content:
            content = render_template(content, context.user_input, context.step_outputs, context.variables)
        if file_url:
            file_url = render_template(file_url, context.user_input, context.step_outputs, context.variables)
        if file_ids_raw:
            file_ids_raw = render_template(file_ids_raw, context.user_input, context.step_outputs, context.variables)
        if file_name:
            file_name = render_template(file_name, context.user_input, context.step_outputs, context.variables)
        if expires_hours:
            expires_hours = render_template(str(expires_hours), context.user_input, context.step_outputs, context.variables)

        # fetch 操作不需要 file_id
        if operation != "fetch" and not file_id:
            return NodeExecutionResult(
                status="failed",
                output=f"{node_title}：未指定文件 ID。",
                error="Missing fileId",
            )

        try:
            session = context.node.get("_session") or context.workflow.get("_session")
            if not session:
                return NodeExecutionResult(
                    status="failed",
                    output=f"{node_title}：缺少数据库会话。",
                    error="Missing session in context",
                )

            workspace_id = context.workflow.get("workspace_id", "default")

            # 05/FR-1/FR-2：以流程触发人身份注入 actor——节点子树内的文件创建归属
            # 触发人（fetch/decompress 经工具执行器自动写入），读写走可见集合过滤。
            # 自动化流程按 member 视角（不携带 Owner/Admin 越权视角，fail-closed）。
            from app.api.v1.identity import set_actor_context

            set_actor_context(context.actor_user_id, role="member")

            # ── read: 读取元数据 ──
            if operation == "read":
                from app.core.agent.tools.file.file_read import _file_read_executor
                result = await _file_read_executor({"file_id": file_id, "workspaceId": workspace_id}, session)
                if not result.ok:
                    return NodeExecutionResult(status="failed",
                        output=f"{node_title}：读取失败 - {result.summary}",
                        error=result.summary)
                data = result.data or {}
                return NodeExecutionResult(status="succeeded",
                    output=f"{node_title}：读取文件 {data.get('name', file_id)} 成功。",
                    inputs={"fileId": file_id}, outputs=data)

            # ── get_content: 读取文本内容 ──
            elif operation == "get_content":
                from app.core.file_system.service import FileService
                svc = FileService(session)
                file_record = await svc.get_file(file_id, workspace_id)
                if not file_record:
                    return NodeExecutionResult(status="failed",
                        output=f"{node_title}：文件 {file_id} 不存在。",
                        error="File not found")
                text_content = (await svc.get_file_content(file_record)).decode("utf-8")
                return NodeExecutionResult(status="succeeded",
                    output=f"{node_title}：已读取文件内容（{len(text_content)} 字符）。",
                    inputs={"fileId": file_id},
                    outputs={"content": text_content, "name": file_record.name, "mime_type": file_record.mime_type})

            # ── write: 覆盖写入 ──
            elif operation == "write":
                if not content:
                    return NodeExecutionResult(status="failed",
                        output=f"{node_title}：未提供要写入的内容。",
                        error="Missing content")
                from app.core.file_system.service import FileService
                svc = FileService(session)
                await svc.update_file_content(file_id, content, workspace_id)
                await session.commit()
                return NodeExecutionResult(status="succeeded",
                    output=f"{node_title}：已覆盖写入 {len(content)} 字符。",
                    inputs={"fileId": file_id, "content": content},
                    outputs={"content": content})

            # ── append: 追加内容 ──
            elif operation == "append":
                if not content:
                    return NodeExecutionResult(status="failed",
                        output=f"{node_title}：未提供要追加的内容。",
                        error="Missing content")
                from app.core.agent.tools.file.file_append import _file_append_executor
                result = await _file_append_executor({"file_id": file_id, "content": content, "workspaceId": workspace_id}, session)
                if not result.ok:
                    return NodeExecutionResult(status="failed",
                        output=f"{node_title}：追加失败 - {result.summary}",
                        error=result.summary)
                return NodeExecutionResult(status="succeeded",
                    output=f"{node_title}：已追加 {len(content)} 字符。",
                    inputs={"fileId": file_id, "content": content}, outputs=result.data or {})

            # ── fetch: 从外部 URL 下载 ──
            elif operation == "fetch":
                if not file_url:
                    return NodeExecutionResult(status="failed",
                        output=f"{node_title}：未提供下载 URL。",
                        error="Missing url")
                from app.core.agent.tools.file.file_fetch import _file_fetch_executor
                params = {"url": file_url, "workspaceId": workspace_id}
                if file_name:
                    params["name"] = file_name
                result = await _file_fetch_executor(params, session)
                if not result.ok:
                    return NodeExecutionResult(status="failed",
                        output=f"{node_title}：下载失败 - {result.summary}",
                        error=result.summary)
                data = result.data or {}
                return NodeExecutionResult(status="succeeded",
                    output=f"{node_title}：已下载文件 {data.get('name', file_url)}。",
                    inputs={"url": file_url}, outputs=data)

            # ── compress: 压缩多个文件 ──
            elif operation == "compress":
                if not file_ids_raw:
                    return NodeExecutionResult(status="failed",
                        output=f"{node_title}：未提供要压缩的文件 ID。",
                        error="Missing fileIds")
                file_ids = [fid.strip() for fid in file_ids_raw.split(",") if fid.strip()]
                if not file_ids:
                    return NodeExecutionResult(status="failed",
                        output=f"{node_title}：文件 ID 列表为空。",
                        error="Empty fileIds")
                from app.core.agent.tools.file.file_compress import _file_compress_executor
                params = {"file_ids": file_ids, "workspaceId": workspace_id}
                if file_name:
                    params["name"] = file_name
                result = await _file_compress_executor(params, session)
                if not result.ok:
                    return NodeExecutionResult(status="failed",
                        output=f"{node_title}：压缩失败 - {result.summary}",
                        error=result.summary)
                data = result.data or {}
                return NodeExecutionResult(status="succeeded",
                    output=f"{node_title}：已压缩 {len(file_ids)} 个文件为 {data.get('name', 'archive.zip')}。",
                    inputs={"fileIds": file_ids}, outputs=data)

            # ── decompress: 解压 zip ──
            elif operation == "decompress":
                from app.core.agent.tools.file.file_decompress import _file_decompress_executor
                result = await _file_decompress_executor({"file_id": file_id, "workspaceId": workspace_id}, session)
                if not result.ok:
                    return NodeExecutionResult(status="failed",
                        output=f"{node_title}：解压失败 - {result.summary}",
                        error=result.summary)
                data = result.data or {}
                return NodeExecutionResult(status="succeeded",
                    output=f"{node_title}：已解压，提取了 {len(data.get('files', []))} 个文件。",
                    inputs={"fileId": file_id}, outputs=data)

            # ── sharing: 生成分享链接 ──
            elif operation == "sharing":
                from app.core.agent.tools.file.file_manage_sharing import _file_manage_sharing_executor
                params = {"file_id": file_id, "workspaceId": workspace_id}
                if expires_hours:
                    params["expires_hours"] = int(expires_hours)
                result = await _file_manage_sharing_executor(params, session)
                if not result.ok:
                    return NodeExecutionResult(status="failed",
                        output=f"{node_title}：生成分享链接失败 - {result.summary}",
                        error=result.summary)
                return NodeExecutionResult(status="succeeded",
                    output=f"{node_title}：已生成分享链接，有效期 {expires_hours} 小时。",
                    inputs={"fileId": file_id}, outputs=result.data or {})

            else:
                return NodeExecutionResult(status="failed",
                    output=f"{node_title}：不支持的操作 '{operation}'。",
                    error=f"Unknown operation: {operation}")

        except Exception as e:
            import traceback
            logger.error("[file] 节点执行异常: node_id=%s error=%s\n%s", node_id, str(e)[:200], traceback.format_exc())
            return NodeExecutionResult(status="failed",
                output=f"{node_title}：文件操作失败。",
                error=str(e)[:500])
