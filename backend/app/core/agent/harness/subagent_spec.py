"""声明式子智能体规范。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, NotRequired, Sequence, TypedDict

if TYPE_CHECKING:
    from app.core.agent.harness.middleware.base import AgentMiddleware


class SubAgentSpec(TypedDict):
    """描述一个 harness 子智能体。"""

    name: str
    description: str
    system_prompt: str
    tools: NotRequired[Sequence[str]]
    model: NotRequired[str | dict]
    middleware: NotRequired[list["AgentMiddleware"]]
    permissions: NotRequired[list[dict[str, Any]]]
    skills: NotRequired[list[str]]
    memory: NotRequired[list[str]]
    max_steps: NotRequired[int]
    response_format: NotRequired[type | dict]


class CompiledSubAgent(TypedDict):
    """已编译为可运行对象的子智能体。"""

    name: str
    description: str
    runnable: Any
