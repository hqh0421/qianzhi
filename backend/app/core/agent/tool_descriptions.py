"""Copilot tool description builders.

对齐 sim：描述生成单独拆层，不把描述拼装逻辑堆在 service / payload 中。
"""

from __future__ import annotations

from app.core.agent.tools.registry import AgentToolDefinition


def get_copilot_tool_description(tool: AgentToolDefinition) -> str:
    return tool.description
