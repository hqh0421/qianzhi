"""Payload builders for the workspace super-agent entrypoint."""

from __future__ import annotations

from typing import Any

from app.services.agent_attachment_service import format_agent_attachment_context
from app.services.agent_profiles.super_agent_profile import (
    build_default_super_agent_system_prompt,
    build_default_super_agent_user_message,
)


def build_workspace_agent_system_prompt(workspace_id: str | None) -> tuple[str, dict[str, Any]]:
    prompt = build_default_super_agent_system_prompt() + "\n当前运行位置：工作区新对话入口。"
    if workspace_id:
        prompt += f"\n当前工作区 ID: {workspace_id}"
    metadata = {
        "workspaceId": workspace_id,
        "mode": "workspace_super_agent",
        "upfrontPolicy": "whitelist+discovery",
    }
    return prompt, metadata


def build_workspace_agent_user_message(
    prompt: str,
    attachments: list[dict[str, Any]],
    resource_refs: list[dict[str, Any]],
    parsed_attachments: list[dict[str, Any]] | None = None,
) -> tuple[str, dict[str, Any]]:
    message, metadata = build_default_super_agent_user_message(prompt, attachments, resource_refs)
    attachment_context = format_agent_attachment_context(parsed_attachments or [])
    if attachment_context:
        message = f"{message}\n\n{attachment_context}"
    parsed_items = parsed_attachments or []
    metadata.update(
        {
            "parsedAttachmentCount": len(parsed_items),
            "parsedAttachmentChars": sum(int(item.get("chars") or 0) for item in parsed_items),
            "attachmentContextLen": len(attachment_context),
        }
    )
    return message, metadata


def build_workspace_agent_mock_response(
    prompt: str,
    workspace_id: str | None,
    resource_refs: list[dict[str, Any]],
) -> str:
    refs = "、".join(f"{item.get('type')}:{item.get('id')}" for item in resource_refs[:5]) or "无"
    return (
        "## 工作区超级智能体\n\n"
        f"工作区: {workspace_id or '未指定'}\n\n"
        f"你的问题: {prompt[:300]}\n\n"
        f"引用资源: {refs}\n\n"
        "当前已切入 workspace_agent 的统一入口改造，后续会继续扩展更多白名单工具与专业子智能体。"
    )
