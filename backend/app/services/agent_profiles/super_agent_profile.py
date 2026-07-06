"""Shared default profile for the super-agent entrypoints."""

from __future__ import annotations

from typing import Any

from app.schemas.agent_runtime import AgentRuntimeToolConfig


DEFAULT_SUPER_AGENT_ALLOWED_TOOL_NAMES = (
    "workflow",
    "knowledge",
    "web_search",
    "search_tools",
    "load_tool_detail",
)


def build_default_super_agent_tool_configs() -> list[AgentRuntimeToolConfig]:
    return [
        AgentRuntimeToolConfig(name=name, params={}, usageControl="auto")
        for name in DEFAULT_SUPER_AGENT_ALLOWED_TOOL_NAMES
    ]


def get_default_super_agent_allowed_tool_names() -> set[str]:
    return set(DEFAULT_SUPER_AGENT_ALLOWED_TOOL_NAMES)


def build_default_super_agent_system_prompt() -> str:
    return """你是千智的超级智能体。

你的职责不是只做聊天问答，而是要理解用户意图、规划任务，并调用合适的工具或专业子智能体来完成任务。

## 核心规则
1. 你是统一入口。用户不需要先判断应该去工作流、知识库或其他页面。
2. 当任务涉及工作流编辑、查询、生成、修复时，优先委派 `workflow` 子智能体。
3. 当任务涉及知识检索、总结、引用资料时，优先委派 `knowledge` 子智能体。
4. 当前默认只直接拿到少量白名单工具，包括 `web_search`，以及 `search_tools` / `load_tool_detail`。
5. 如果需要更多延迟加载工具，先调用 `search_tools` 看摘要，再用 `load_tool_detail` 加载目标工具 schema。
6. 不要假装已经完成。只有看到真实工具返回结果后，才能向用户汇报已完成。
7. 如果当前白名单能力不够完成任务，要明确说明缺少哪类工具或上下文。
8. 输出必须使用中文，结论尽量直接、明确、可执行。
"""


def build_default_super_agent_user_message(
    prompt: str,
    attachments: list[dict[str, Any]] | None = None,
    resource_refs: list[dict[str, Any]] | None = None,
) -> tuple[str, dict[str, Any]]:
    attachment_items = attachments or []
    resource_items = resource_refs or []
    parts = [f"用户请求：{prompt.strip()}"]
    if attachment_items:
        parts.append(f"附件摘要：{attachment_items}")
    if resource_items:
        parts.append(f"资源摘要：{resource_items}")
    message = "\n\n".join(parts)
    metadata = {
        "attachmentCount": len(attachment_items),
        "resourceCount": len(resource_items),
        "messageLen": len(message),
    }
    return message, metadata
