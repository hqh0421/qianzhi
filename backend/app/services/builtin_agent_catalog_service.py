"""Read-only product catalog for code-registered built-in sub-agents."""

from __future__ import annotations

from typing import Any

from app.core.agent.agents import create_default_subagent_registry


_PRESENTATION = {
    "workflow": {
        "display_name": "工作流智能体",
        "category": "自动化",
        "icon_key": "workflow",
    },
    "knowledge": {
        "display_name": "知识库智能体",
        "category": "知识检索",
        "icon_key": "knowledge",
    },
    "research": {
        "display_name": "联网调研智能体",
        "category": "研究",
        "icon_key": "research",
    },
}


def list_builtin_subagents() -> list[dict[str, Any]]:
    """Project real runtime definitions into a stable, non-secret UI model."""

    items: list[dict[str, Any]] = []
    for definition in create_default_subagent_registry().list():
        presentation = _PRESENTATION.get(
            definition.name,
            {
                "display_name": definition.name,
                "category": "系统能力",
                "icon_key": "agent",
            },
        )
        items.append(
            {
                "id": definition.name,
                "display_name": presentation["display_name"],
                "description": definition.description,
                "category": presentation["category"],
                "icon_key": presentation["icon_key"],
                "source_type": "system",
                "kind": "subagent",
                "status": "published",
                "runtime_mode": "react",
                "invocation_modes": ["super_agent"],
                "tool_names": list(definition.tools),
                "max_steps": definition.max_steps,
                "max_parallel_tools": definition.max_parallel_tools,
                "can_run_standalone": False,
                "can_delegate": True,
            }
        )
    return items
