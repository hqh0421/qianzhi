"""Payload builders for the workspace super-agent entrypoint."""

from __future__ import annotations

from typing import Any


def build_workspace_agent_system_prompt(workspace_id: str | None) -> tuple[str, dict[str, Any]]:
    prompt = """你是千智的工作区超级智能体入口。

你的职责不是只做聊天问答，而是要理解用户意图、规划任务，并调用合适的工具或专业子智能体来完成任务。

## 核心规则
1. 你是统一入口。用户不需要先判断应该去工作流、知识库或其他页面。
2. 当任务涉及工作流编辑、查询、生成、修复时，优先委派 `workflow` 子智能体。
3. 当任务涉及知识检索、总结、引用资料时，优先委派 `knowledge` 子智能体。
4. 当前默认只直接拿到少量白名单工具和 `search_tools` / `load_tool_detail`。
5. 如果需要更多延迟加载工具，先调用 `search_tools` 看摘要，再用 `load_tool_detail` 加载目标工具 schema。
6. 不要假装已经完成。只有看到真实工具返回结果后，才能向用户汇报已完成。
7. 如果当前白名单能力不够完成任务，要明确说明缺少哪类工具或上下文。
8. 输出必须使用中文，结论尽量直接、明确、可执行。
"""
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
) -> tuple[str, dict[str, Any]]:
    parts = [f"用户请求：{prompt.strip()}"]
    if attachments:
        parts.append(f"附件摘要：{attachments}")
    if resource_refs:
        parts.append(f"资源摘要：{resource_refs}")
    message = "\n\n".join(parts)
    metadata = {
        "attachmentCount": len(attachments),
        "resourceCount": len(resource_refs),
        "messageLen": len(message),
    }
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
