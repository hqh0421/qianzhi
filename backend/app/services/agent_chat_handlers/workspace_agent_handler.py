"""Workspace-agent handler for the generic agent chat dispatcher."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.agent_chat import AgentChatRequest, AgentChatResponse
from app.services.agent_branch_resolver import AgentBranch
from app.services.agent_chat_handlers.common import (
    build_history_messages,
    complete_text_turn,
    log_agent_turn_end,
    log_agent_turn_start,
    summarize_attachments,
    summarize_resource_refs,
)
from app.services.agent_session_service import resolve_agent_session

WORKSPACE_HISTORY_LIMIT = 20


async def handle_workspace_agent_chat(
    session: AsyncSession,
    branch: AgentBranch,
    request: AgentChatRequest,
    model_config: Any | None = None,
    progress_callback=None,
    *,
    abort_signal=None,
) -> AgentChatResponse:
    """Execute a workspace-scoped generic assistant turn."""

    del progress_callback, abort_signal
    session_context = await resolve_agent_session(
        session,
        surface=branch.surface,
        workflow_id=branch.workflow_id,
        workspace_id=branch.workspace_id,
        conversation_id=request.conversation_id,
        title="工作区助手",
    )
    started_at = log_agent_turn_start(branch, request, session_context.conversation.id)
    attachment_summary = summarize_attachments(request.attachments)
    resource_summary = summarize_resource_refs(request.resource_refs)

    await session_context.repository.add_message(
        session_context.conversation,
        role="user",
        content=request.prompt,
        metadata={
            "source": "workspace_agent_chat",
            "attachments": attachment_summary,
            "resourceRefs": resource_summary,
        },
    )
    history_rows = await session_context.repository.list_messages(
        session_context.conversation.id,
        limit=WORKSPACE_HISTORY_LIMIT + 1,
    )
    # 使用上下文压缩服务
    from app.services.context_compression_service import compress_if_needed
    history_messages = await compress_if_needed(
        session,
        session_context.conversation,
        history_rows[:-1],
        model_config,
    )
    messages = _build_workspace_messages(
        history_messages,
        request.prompt,
        branch.workspace_id,
        attachment_summary,
        resource_summary,
    )

    response_text, token_count, model_name = await complete_text_turn(
        messages=messages,
        model_config=model_config,
        mock_text=_build_mock_workspace_response(request.prompt, branch.workspace_id, resource_summary),
    )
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
            "resourceCount": len(resource_summary),
        },
    )

    await session_context.repository.add_message(
        session_context.conversation,
        role="assistant",
        content=response_text,
        metadata={
            "source": "workspace_agent_chat",
            "model": model_name,
            "tokens": token_count,
            "trace": trace,
            "attachments": attachment_summary,
            "resourceRefs": resource_summary,
        },
    )

    return AgentChatResponse(
        surface=branch.surface,
        workflowId=branch.workflow_id,
        workspaceId=branch.workspace_id,
        conversationId=session_context.conversation.id,
        content=response_text,
        status="succeeded",
        toolCalls=[],
        workflowDiff={},
        workflow=None,
        errors=[],
    )


def _build_workspace_messages(
    history_messages,
    prompt: str,
    workspace_id: str | None,
    attachments: list[dict[str, Any]],
    resource_refs: list[dict[str, Any]],
) -> list[dict[str, str]]:
    system_parts = [
        "你是千智工作区助手。",
        "你的职责是面向整个工作区提供通用问答、方案整理、资源理解和执行建议。",
        "优先给出直接可用的答案，不要把用户推回给工作流编辑器。",
        "如果上下文不足，先基于已知信息给出可执行版本，再说明缺什么。",
        "输出必须使用中文。",
    ]
    if workspace_id:
        system_parts.append(f"当前工作区 ID: {workspace_id}")

    user_parts = [prompt.strip()]
    if attachments:
        user_parts.append(f"附件摘要: {attachments}")
    if resource_refs:
        user_parts.append(f"资源摘要: {resource_refs}")

    messages: list[dict[str, str]] = [{"role": "system", "content": "\n".join(system_parts)}]
    messages.extend({"role": item.role, "content": item.content} for item in history_messages)
    messages.append({"role": "user", "content": "\n\n".join(user_parts)})
    return messages


def _build_mock_workspace_response(prompt: str, workspace_id: str | None, resource_refs: list[dict[str, Any]]) -> str:
    refs = "、".join(f"{item.get('type')}:{item.get('id')}" for item in resource_refs[:5]) or "无"
    return (
        "## 工作区助手\n\n"
        f"工作区: {workspace_id or '未指定'}\n\n"
        f"你的问题: {prompt[:300]}\n\n"
        f"引用资源: {refs}\n\n"
        "当前已走通通用 workspace_agent 分支，后续会继续补资源深度消费和工具调用。"
    )
