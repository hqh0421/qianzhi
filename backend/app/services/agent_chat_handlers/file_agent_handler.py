"""File-agent handler for the generic agent chat dispatcher."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.tools.file.parser import parse_file
from app.schemas.agent_chat import AgentChatRequest, AgentChatResponse
from app.schemas.agent_runtime import AgentCitation
from app.services.agent_branch_resolver import AgentBranch
from app.services.agent_chat_handlers.common import (
    build_history_messages,
    complete_text_turn,
    emit_progress,
    log_agent_turn_end,
    log_agent_turn_start,
    summarize_attachments,
    summarize_resource_refs,
)
from app.services.agent_session_service import resolve_agent_session
from app.services.conversation_title_service import auto_title_after_first_turn
from app.services.object_storage_service import ObjectStorageService

FILE_HISTORY_LIMIT = 12


async def handle_file_agent_chat(
    session: AsyncSession,
    branch: AgentBranch,
    request: AgentChatRequest,
    model_config: Any | None = None,
    progress_callback=None,
    *,
    abort_signal=None,
) -> AgentChatResponse:
    """Execute a file-scoped generic assistant turn."""

    del abort_signal
    if not request.attachments:
        raise ValueError("file_agent 至少需要一个附件")

    session_context = await resolve_agent_session(
        session,
        surface=branch.surface,
        workflow_id=branch.workflow_id,
        workspace_id=branch.workspace_id,
        conversation_id=request.conversation_id,
        title="文件助手",
    )
    started_at = log_agent_turn_start(branch, request, session_context.conversation.id)
    attachment_summary = summarize_attachments(request.attachments)
    resource_summary = summarize_resource_refs(request.resource_refs)

    await session_context.repository.add_message(
        session_context.conversation,
        role="user",
        content=request.prompt,
        metadata={
            "source": "file_agent_chat",
            "attachments": attachment_summary,
            "resourceRefs": resource_summary,
        },
    )

    await emit_progress(progress_callback, {"type": "model_step_started", "step": 1})
    await emit_progress(progress_callback, {
        "type": "model_step_completed",
        "step": 1,
        "toolCalls": ["parse_files"],
    })
    await emit_progress(progress_callback, {"type": "tool_started", "tool": "parse_files"})
    parsed_files = await _parse_attachments(request.attachments)
    await emit_progress(progress_callback, {
        "type": "tool_completed",
        "tool": "parse_files",
        "ok": True,
        "summary": f"已解析 {len(parsed_files)} 个文件",
    })
    history_rows = await session_context.repository.list_messages(
        session_context.conversation.id,
        session_context.conversation.workspace_id,
        limit=FILE_HISTORY_LIMIT + 1,
    )
    # 使用上下文压缩服务
    from app.services.context_compression_service import compress_if_needed
    history_messages = await compress_if_needed(
        session,
        session_context.conversation,
        history_rows[:-1],
        model_config,
    )
    messages = _build_file_messages(history_messages, request.prompt, parsed_files)

    await emit_progress(progress_callback, {"type": "model_step_started", "step": 2})
    response_text, token_count, model_name = await complete_text_turn(
        messages=messages,
        model_config=model_config,
        mock_text=_build_mock_file_response(request.prompt, parsed_files),
    )
    await emit_progress(progress_callback, {
        "type": "model_step_completed",
        "step": 2,
        "contentPreview": response_text[:240],
    })
    citations = _build_file_citations(parsed_files)
    trace = log_agent_turn_end(
        branch,
        session_context.conversation.id,
        "succeeded",
        response_text,
        started_at=started_at,
        token_count=token_count,
        extra={
            "model": model_name,
            "attachmentCount": len(attachment_summary),
            "parsedFileCount": len(parsed_files),
            "parsedFiles": [{"name": item["name"], "chars": item["chars"]} for item in parsed_files],
        },
    )

    await session_context.repository.add_message(
        session_context.conversation,
        role="assistant",
        content=response_text,
        metadata={
            "source": "file_agent_chat",
            "model": model_name,
            "tokens": token_count,
            "trace": trace,
            "attachments": attachment_summary,
            "resourceRefs": resource_summary,
            "parsedFiles": parsed_files,
            "citations": [citation.model_dump(by_alias=True) for citation in citations],
        },
    )
    await auto_title_after_first_turn(
        session,
        session_context.conversation,
        session_context.repository,
        user_prompt=request.prompt,
        assistant_response=response_text,
        model_config=model_config,
    )

    return AgentChatResponse(
        surface=branch.surface,
        workflowId=branch.workflow_id,
        workspaceId=branch.workspace_id,
        conversationId=session_context.conversation.id,
        content=response_text,
        status="succeeded",
        toolCalls=[],
        citations=citations,
        workflowDiff={},
        workflow=None,
        errors=[],
    )


def _build_file_citations(parsed_files: list[dict[str, Any]]) -> list[AgentCitation]:
    citations: list[AgentCitation] = []
    for item in parsed_files[:8]:
        name = str(item.get("name") or "附件")
        citations.append(
            AgentCitation(
                type="file",
                title=name,
                documentName=name,
                snippet=str(item.get("content") or "")[:260],
                toolName="file_agent",
                sourceIndex=len(citations) + 1,
            )
        )
    return citations


async def _parse_attachments(attachments: list[Any]) -> list[dict[str, Any]]:
    storage = ObjectStorageService()
    results: list[dict[str, Any]] = []
    for attachment in attachments[:3]:
        payload = attachment.model_dump(by_alias=True) if hasattr(attachment, "model_dump") else attachment
        url = str(payload.get("url") or "").strip()
        if not url:
            continue
        filename = str(payload.get("name") or "file")
        if not storage.is_minio_url(url):
            continue
        object_name = storage.extract_object_name_from_url(url)
        if not object_name:
            continue
        buffer, _ = await storage.download_bytes(object_name)
        result = await parse_file(buffer, filename=filename, mime_type=str(payload.get("contentType") or ""))
        results.append(
            {
                "name": filename,
                "chars": len(result.content or ""),
                "error": result.error,
                "metadata": result.metadata,
                "content": (result.content or "")[:4000],
            }
        )
    return results


def _build_file_messages(history_messages, prompt: str, parsed_files: list[dict[str, Any]]) -> list[dict[str, str]]:
    system = (
        "你是千智文件助手。\n"
        "你的职责是基于上传的附件做提取、总结、结构化理解和回答。\n"
        "优先引用文件内容本身，不要脱离文件臆测。\n"
        "输出必须使用中文。"
    )
    file_blocks = []
    for item in parsed_files:
        file_blocks.append(
            f"文件: {item['name']}\n字符数: {item['chars']}\n错误: {item.get('error') or '无'}\n内容:\n{item['content']}"
        )
    user_content = prompt.strip() + "\n\n" + "\n\n".join(file_blocks)
    messages: list[dict[str, str]] = [{"role": "system", "content": system}]
    messages.extend({"role": item.role, "content": item.content} for item in history_messages)
    messages.append({"role": "user", "content": user_content})
    return messages


def _build_mock_file_response(prompt: str, parsed_files: list[dict[str, Any]]) -> str:
    names = "、".join(item["name"] for item in parsed_files) or "无附件"
    return (
        "## 文件助手\n\n"
        f"文件: {names}\n\n"
        f"你的问题: {prompt[:300]}\n\n"
        "当前已完成附件解析主链路，后续继续补文件引用高亮、结构化抽取模板和 trace 细化。"
    )
