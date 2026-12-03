"""开放接入面（模块 07 §11 · 07/FR-V2-4）：千智作为 remote MCP Server。

期一工具投影（按用户可见集合，FR-V2-4 验收口径）：
- ``search_knowledge``：知识库检索（可选指定知识库；缺省遍历本人可见知识库）
- ``run_workflow``：工作流调用（同步执行，返回运行 ID 与状态）

鉴权：ASGI 包装层实时校验 ``Authorization: Bearer qat_*`` 个人接入凭据
（撤销即失效），通过后注入操作者上下文——投影工具与可见性解析复用统一
权限语义（核心决策 5）；每次工具调用审计可溯源凭据。

协议面：官方 mcp SDK（MIT）FastMCP streamable HTTP——不自研协议。
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any

from app.libs.logging import get_logger

logger = get_logger("service.mcp_server")

_MCP_SERVER_NAME = "qianzhi-workspace"


async def _audit_tool_call(workspace_id: str, actor_id: str, tool: str, args: dict) -> None:
    try:
        from app.db.session_factory import session_factory
        from app.services.identity_service import append_audit_log

        async with session_factory.create_session() as session:
            await append_audit_log(
                session,
                workspace_id=workspace_id,
                actor_id=actor_id,
                action="mcp.tool_call",
                resource_type="mcp_tool",
                resource_id=tool,
                metadata={"tool": tool, "args": json.dumps(args, ensure_ascii=False, default=str)[:1000]},
            )
            await session.commit()
    except Exception:
        logger.exception("Failed to append mcp.tool_call audit: tool=%s", tool)


def _auth_asgi_wrapper(asgi_app):
    """实时凭据校验 + 操作者上下文注入（撤销即 401，无缓存旁路）。"""

    async def wrapper(scope, receive, send):
        if scope["type"] != "http":
            await asgi_app(scope, receive, send)
            return
        from app.api.v1.identity import set_actor_context, set_workspace_context
        from app.db.session_factory import session_factory
        from app.services.agent_access_token_service import authenticate_access_token

        headers = {k.lower(): v for k, v in scope.get("headers", []) or []}
        raw_token = headers.get(b"authorization", b"").decode("utf-8", errors="replace")
        token = raw_token.removeprefix("Bearer ").removeprefix("bearer ").strip()
        async with session_factory.create_session() as session:
            credential = await authenticate_access_token(session, token)
        if credential is None:
            await send(
                {
                    "type": "http.response.start",
                    "status": 401,
                    "headers": [(b"content-type", b"application/json")],
                }
            )
            await send({"type": "http.response.body", "body": b'{"error":"invalid or revoked access token"}'})
            return
        # 投影工具与可见性解析按凭据属主视角执行（member 视角，不携带 Admin 越权）；
        # 工作区上下文绑定凭据签发工作区（外部调用无请求头工作区）。
        set_actor_context(credential.user_id, role="member")
        set_workspace_context(credential.workspace_id)
        scope.setdefault("state", {})
        if isinstance(scope.get("state"), dict):
            scope["state"]["access_token_id"] = credential.id
            scope["state"]["workspace_id"] = credential.workspace_id
            scope["state"]["actor_user_id"] = credential.user_id
        await asgi_app(scope, receive, send)

    return wrapper


def _register_tools(mcp) -> None:
    """期一工具投影：知识检索 + 工作流调用（最小权限投影的最小集）。"""

    @mcp.tool()
    async def search_knowledge(query: str, top_k: int = 5, knowledge_base_id: str | None = None) -> dict[str, Any]:
        """检索当前用户可见知识库中的相关文档片段。"""
        from app.api.v1.identity import current_actor_context, current_workspace_id

        actor = current_actor_context()
        actor_id = actor.user_id if actor else None
        workspace_id = current_workspace_id()
        await _audit_tool_call(
            workspace_id, actor_id or "", "search_knowledge", {"query": query[:200]}
        )

        from app.services.knowledge_service import KnowledgeService

        service = KnowledgeService()
        results: list[dict[str, Any]] = []
        from app.schemas.knowledge import RetrieveRequest

        if knowledge_base_id:
            targets = [knowledge_base_id]
        else:
            kbs, _ = await service.list_kbs(workspace_id, page=1, page_size=20)
            targets = [item["kb"].id for item in kbs]
        for kb_id in targets[:20]:
            try:
                resp = await service.retrieve(
                    kb_id,
                    workspace_id,
                    RetrieveRequest(query=query, top_k=top_k, search_method="hybrid_search"),
                )
                for r in resp.results:
                    results.append(
                        {
                            "knowledge_base_id": kb_id,
                            "document_id": r.document_id,
                            "document_name": r.document_name,
                            "content": r.content[:1200],
                            "score": r.score,
                        }
                    )
            except ValueError:
                continue  # 不可见/不存在——按不存在处理，不中断其余库
        results.sort(key=lambda item: item.get("score") or 0, reverse=True)
        return {"results": results[:top_k], "total": len(results)}

    @mcp.tool()
    async def run_workflow(workflow_id: str, input_variables: dict[str, Any] | None = None) -> dict[str, Any]:
        """触发一次工作流运行（同步等待完成，返回运行 ID 与状态）。"""
        from app.api.v1.identity import current_actor_context, current_workspace_id

        actor = current_actor_context()
        actor_id = actor.user_id if actor else None
        workspace_id = current_workspace_id()
        await _audit_tool_call(workspace_id, actor_id or "", "run_workflow", {"workflow_id": workflow_id})

        from app.services import workflow_service
        from app.services.model_service import ModelConfigService

        from app.db.session_factory import session_factory

        async with session_factory.create_session() as session:
            config = await ModelConfigService(session).get_config(workspace_id)
            result = await workflow_service.run_workflow(
                workflow_id,
                "",
                workspace_id=workspace_id,
                model_config=config,
                session=session,
                input_variables=input_variables or {},
                actor_user_id=actor_id,
                invocation_source="mcp",
            )
        return {"runId": result.get("id"), "status": result.get("status")}




def _ensure_pywin32_paths() -> None:
    """Windows 本地开发态（基础解释器 + PYTHONPATH 布局）补 pywin32 路径。

    site.pth 不处理 PYTHONPATH 目录，故在 import SDK 前自补 sys.path 与 DLL
    目录；镜像/venv 正常布局下 pywintypes 可直接导入，本函数为 no-op。
    """
    if sys.platform != "win32":
        return
    try:
        import pywintypes  # noqa: F401

        return
    except ImportError:
        pass
    site_dirs = [p for p in sys.path if "site-packages" in p.lower()]
    if not site_dirs:
        return
    sp = site_dirs[0]
    win32_dir = os.path.join(sp, "win32")
    lib_dir = os.path.join(win32_dir, "lib")
    sys32_dir = os.path.join(sp, "pywin32_system32")
    for path in (win32_dir, lib_dir, sys32_dir):
        if os.path.isdir(path) and path not in sys.path:
            sys.path.append(path)
    if os.path.isdir(sys32_dir):
        os.add_dll_directory(sys32_dir)
        os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + sys32_dir


def build_mcp_server():
    """构建带鉴权包装的 streamable HTTP ASGI 应用（挂载到 /api/v1/mcp）。"""
    _ensure_pywin32_paths()
    from mcp.server.fastmcp import FastMCP

    mcp = FastMCP(_MCP_SERVER_NAME)
    _register_tools(mcp)
    return _auth_asgi_wrapper(mcp.streamable_http_app())
