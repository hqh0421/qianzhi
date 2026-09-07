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
    "NativeSubAgentSpec",
    "QianzhiAgentState",
    "SubAgentSpec",
    "build_native_subagent_specs",
]


def __getattr__(name):
    # Native dependencies are optional; importing the legacy SDK must continue to work.
    if name == "create_langgraph_agent":
        from app.core.agent.harness.langgraph import create_langgraph_agent

        globals()[name] = create_langgraph_agent
        return create_langgraph_agent
    if name in {"NativeSubAgentSpec", "build_native_subagent_specs"}:
        from app.core.agent.framework.langchain_subagents import NativeSubAgentSpec, build_native_subagent_specs

        globals().update(
            NativeSubAgentSpec=NativeSubAgentSpec,
            build_native_subagent_specs=build_native_subagent_specs,
        )
        return globals()[name]
    raise AttributeError(name)
