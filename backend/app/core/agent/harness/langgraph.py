"""Opt-in high-code Harness backed by the actual LangChain/LangGraph engine."""

from app.core.agent.framework.contracts import AgentDefinition
from app.core.agent.framework.langchain_model import create_langchain_chat_model, model_config_fingerprint
from app.core.agent.framework.langchain_tools import adapt_tool
from app.core.agent.langgraph_runtime import LangGraphRuntime
from app.core.agent.tools.registry import AgentToolRegistry


def create_langgraph_agent(
    definition: AgentDefinition,
    *,
    model=None,
    model_config=None,
    model_provider=None,
    tools,
    checkpointer,
    revision: str,
    middleware=(),
    persistence=None,
) -> LangGraphRuntime:
    """The trusted host resolves identity, tool implementations, model and persistence.

    ``revision`` must change when host code, model configuration or middleware changes.
    Middleware is trusted Python code; tools contributed by it must be registered here.
    """
    if not revision or checkpointer is None:
        raise ValueError("Explicit host revision and checkpointer are required")
    if (model is None) == (model_config is None):
        raise ValueError("Provide exactly one of model or model_config")
    if model_config is not None:
        model = create_langchain_chat_model(model_config, provider=model_provider)
        revision = f"{revision}:model:{model_config_fingerprint(model_config)}"
    if persistence is not None and persistence.checkpointer is not checkpointer:
        raise ValueError("Checkpointer must belong to the supplied open persistence resources")
    if definition.execution_mode not in ("react", "function_calling"):
        raise ValueError("Native adapter currently supports react/function_calling only")
    if any(getattr(item, "tools", None) for item in middleware):
        raise ValueError("Register middleware tools explicitly through the host tool registry")
    registry = AgentToolRegistry()
    available = {}
    for tool in tools:
        if tool.name in available:
            raise ValueError(f"Duplicate host tool: {tool.name}")
        available[tool.name] = tool
    if set(available) != set(definition.tools):
        raise ValueError("Host tools must exactly match AgentDefinition.tools")
    for tool in available.values():
        registry.register(tool)
    return LangGraphRuntime(
        definition,
        model,
        [adapt_tool(available[name], registry) for name in definition.tools],
        checkpointer=checkpointer,
        middleware=middleware,
        revision=revision,
        persistence=persistence,
        tool_fingerprint=[
            (
                name,
                available[name].requires_approval,
                available[name].input_schema_override
                if available[name].input_schema_override is not None
                else available[name].input_model.model_json_schema(),
            )
            for name in definition.tools
        ],
    )
