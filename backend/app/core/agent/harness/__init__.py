"""千智 Agent Harness：高码场景组装层。"""

from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.harness.backends import BackendProtocol, MockBackend
from app.core.agent.harness.create_agent import HarnessAgent, create_agent, create_agent_from_definition
from app.core.agent.harness.middleware import AgentMiddleware
from app.core.agent.harness.state import QianzhiAgentState
from app.core.agent.harness.subagent_spec import CompiledSubAgent, SubAgentSpec

__all__ = [
    "AgentDefinition",
    "AgentExecutionContext",
    "create_agent_from_definition",
    "create_langgraph_agent",
    "AgentMiddleware",
    "BackendProtocol",
    "CompiledSubAgent",
    "create_agent",
    "HarnessAgent",
    "MockBackend",
    "QianzhiAgentState",
    "SubAgentSpec",
]


def __getattr__(name):
    # Native dependencies are optional; importing the legacy SDK must continue to work.
    if name == "create_langgraph_agent":
        from app.core.agent.harness.langgraph import create_langgraph_agent

        globals()[name] = create_langgraph_agent
        return create_langgraph_agent
    raise AttributeError(name)
