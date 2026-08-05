"""Shared helpers for generic agent chat handlers."""

from __future__ import annotations

import time
from typing import Any

from app.core.model.openai_provider import create_provider
from app.core.model.provider import resolve_thinking_level
from app.libs.logging import get_logger, safe_log_preview
from app.schemas.agent_chat import AgentChatRequest
from app.schemas.agent_runtime import AgentRuntimeMessage
from app.services.agent_branch_resolver import AgentBranch

logger = get_logger("service.agent_chat.common")

FALLBACK_HISTORY_PREFIXES = (
    "Agent executed tools:",
    "Agent run completed.",
    "Agent run failed:",
)


async def emit_progress(callback, event: dict[str, Any]) -> None:
    """Emit a runtime event when the current chat surface supports streaming."""
    if callback is not None:
        await callback(event)


def is_low_value_assistant_history(content: str) -> bool:
    """Return True for runtime fallback text that should not pollute later turns."""

    text = (content or "").strip()
    if not text:
        return False
    return any(text.startswith(prefix) for prefix in FALLBACK_HISTORY_PREFIXES)


def build_history_messages(rows) -> list[AgentRuntimeMessage]:
    messages: list[AgentRuntimeMessage] = []
    dropped_fallbacks = 0
    for row in rows:
        if row.role not in {"user", "assistant", "system"}:
            continue
        content = (row.content or "").strip()
        if not content:
            continue
        if row.role == "assistant" and is_low_value_assistant_history(content):
            dropped_fallbacks += 1
            continue
        messages.append(AgentRuntimeMessage(role=row.role, content=content))
    if dropped_fallbacks:
        logger.info("Dropped low-value assistant fallback history messages: count=%d", dropped_fallbacks)
    return messages


def summarize_attachments(attachments: list[Any]) -> list[dict[str, Any]]:
    summary: list[dict[str, Any]] = []
    for item in attachments[:10]:
        if hasattr(item, "model_dump"):
            payload = item.model_dump(by_alias=True)
        elif isinstance(item, dict):
            payload = item
        else:
            continue
        summary.append(
            {
                "id": payload.get("id", ""),
                "name": payload.get("name", ""),
                "size": payload.get("size", 0),
                "contentType": payload.get("contentType") or payload.get("content_type") or "",
            }
        )
    return summary


def summarize_resource_refs(resource_refs: list[Any]) -> list[dict[str, Any]]:
    summary: list[dict[str, Any]] = []
    for item in resource_refs[:20]:
        if hasattr(item, "model_dump"):
            payload = item.model_dump(by_alias=True)
        elif isinstance(item, dict):
            payload = item
        else:
            continue
        summary.append(
            {
                "type": payload.get("type", "resource"),
                "id": payload.get("id", ""),
                "title": payload.get("title") or "",
                "active": payload.get("active"),
            }
        )
    return summary


def log_agent_turn_start(branch: AgentBranch, request: AgentChatRequest, conversation_id: str | None) -> float:
    started_at = time.perf_counter()
    attachment_summary = summarize_attachments(request.attachments)
    resource_summary = summarize_resource_refs(request.resource_refs)
    logger.info(
        "Agent turn start: surface=%s scopeType=%s scopeId=%s conversation=%s prompt=%s attachments=%s resources=%s",
        branch.surface,
        branch.scope_type,
        branch.scope_id or "-",
        conversation_id or request.conversation_id or "-",
        safe_log_preview(request.prompt, 300),
        safe_log_preview(attachment_summary, 1000),
        safe_log_preview(resource_summary, 1200),
    )
    return started_at


def log_agent_turn_end(
    branch: AgentBranch,
    conversation_id: str,
    status: str,
    content: str,
    *,
    started_at: float,
    token_count: int = 0,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    duration_ms = int((time.perf_counter() - started_at) * 1000)
    trace = {
        "surface": branch.surface,
        "scopeType": branch.scope_type,
        "scopeId": branch.scope_id,
        "workflowId": branch.workflow_id,
        "workspaceId": branch.workspace_id,
        "conversationId": conversation_id,
        "status": status,
        "durationMs": duration_ms,
        "tokenCount": token_count,
    }
    if extra:
        trace.update(extra)
    logger.info(
        "Agent turn end: surface=%s conversation=%s status=%s durationMs=%d tokens=%d extra=%s content=%s",
        branch.surface,
        conversation_id,
        status,
        duration_ms,
        token_count,
        safe_log_preview(extra or {}, 1600),
        safe_log_preview(content, 600),
    )
    return trace


async def complete_text_turn(
    *,
    messages: list[dict[str, str]],
    model_config: Any | None,
    mock_text: str,
) -> tuple[str, int, str]:
    if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
        provider = create_provider(
            model_config.provider_id,
            model_config.base_url,
            model_config.api_key,
            is_full_url=getattr(model_config, "is_full_url", False),
        )
        response = await provider.chat_completion(
            model=model_config.model,
            messages=messages,
            temperature=model_config.temperature,
            max_tokens=model_config.max_tokens,
            thinking_level=resolve_thinking_level(model_config=model_config),
        )
        text = response.text or ""
        return text, response.input_tokens + response.output_tokens, model_config.model

    return mock_text, max(120, min(2400, len(mock_text) // 2)), "mock-deepseek-chat"
