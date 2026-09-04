"""子智能体委派 middleware。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.core.agent.harness.middleware.base import AgentMiddleware

if TYPE_CHECKING:
    from app.core.agent.subagent import SubAgentDefinition


class SubAgentMiddleware(AgentMiddleware):
    """把声明式子智能体规范编译为 SubAgentDefinition 并注册到 runtime。"""

    name = "subagents"

    def __init__(self, subagents: list[SubAgentDefinition]) -> None:
        self.subagents = subagents

    def compiled(self) -> list[SubAgentDefinition]:
        return list(self.subagents)
