"""Opt-in high-code Harness backed by the native agent engine."""

from typing import Any

from app.core.agent.framework.contracts import AgentDefinition
from app.core.agent.framework.host_tools import adapt_tool
from app.core.agent.framework.model_adapter import create_chat_model, model_config_fingerprint
from app.core.agent.framework.native_subagents import NativeSubAgentSpec, adapt_native_subagent
from app.core.agent.graph_runtime import GraphRuntime
from app.core.agent.tools.registry import AgentToolRegistry


def create_native_agent(
    definition: AgentDefinition,
    *,
    model=None,
    model_config=None,
    model_provider=None,
    tools,
    checkpointer,
    revision: str,
    middleware=(),
    hooks=(),
    persistence=None,
    subagents: tuple[NativeSubAgentSpec, ...] = (),
    subagent_model_configs: dict[str, Any] | None = None,
    resource_budget=None,
) -> GraphRuntime:
    """The trusted host resolves identity, tool implementations, model and persistence.

    ``revision`` must change when host code, model configuration or middleware changes.
    Middleware is trusted Python code; tools contributed by it must be registered here.
    ``hooks`` are pure wire-level patches: they cannot change state or tool visibility,
    so they never participate in the revision fingerprint.
    """
    if not revision or checkpointer is None:
        raise ValueError("Explicit host revision and checkpointer are required")
    if (model is None) == (model_config is None):
        raise ValueError("Provide exactly one of model or model_config")
    if model_config is not None:
        model = create_chat_model(model_config, provider=model_provider)
        revision = f"{revision}:model:{model_config_fingerprint(model_config)}"
    if persistence is not None and persistence.checkpointer is not checkpointer:
        raise ValueError("Checkpointer must belong to the supplied open persistence resources")
    if definition.execution_mode not in ("react", "function_calling", "plan_and_execute"):
        raise ValueError("Native adapter currently supports react/function_calling/plan_and_execute only")
    required_plan_middleware = [
        item for item in middleware if getattr(item, "qianzhi_required_plan", False)
    ]
    if definition.execution_mode == "plan_and_execute" and len(required_plan_middleware) != 1:
        raise ValueError("Native plan_and_execute requires exactly one required-plan middleware")
    if definition.execution_mode != "plan_and_execute" and required_plan_middleware:
        raise ValueError("Required-plan middleware is only valid for plan_and_execute")
    middleware_tools = [tool for item in middleware for tool in (getattr(item, "tools", None) or ())]
    middleware_tool_names = {getattr(tool, "name", "") for tool in middleware_tools}
    if "" in middleware_tool_names or len(middleware_tool_names) != len(middleware_tools):
        raise ValueError("Native middleware tools must have unique non-empty names")
    registry = AgentToolRegistry()
    available = {}
    for tool in tools:
        if tool.name in available:
            raise ValueError(f"Duplicate host tool: {tool.name}")
        available[tool.name] = tool
    subagent_names = {spec.definition.name for spec in subagents}
    declared_sources = [set(available), subagent_names, middleware_tool_names]
    if len(subagent_names) != len(subagents) or any(
        declared_sources[left] & declared_sources[right]
        for left in range(len(declared_sources))
        for right in range(left + 1, len(declared_sources))
    ):
        raise ValueError("Native host, subagent and middleware tool names must be unique")
    if set().union(*declared_sources) != set(definition.tools):
        import os as _os

        if _os.environ.get("UNION_DEBUG"):
            print(
                f"[union] def.tools={set(definition.tools)} union={set().union(*declared_sources)} "
                f"host={set(available)} subs={subagent_names} middleware={middleware_tool_names}",
                flush=True,
            )
        raise ValueError("Host, subagent and middleware tools must exactly match AgentDefinition.tools")
    for tool in available.values():
        registry.register(tool)
    if resource_budget is not None:
        registry.attach_resource_budget(resource_budget)
    # 14/ME-1 角色模型拆分：子代理可按职责使用独立模型（executor 类用快速模型，
    # supervisor 用 main 强模型）。未配置的子代理继承 supervisor 模型；配置了独立
    # 模型的子代理，revision 追加该模型指纹段——模型变更传导到 checkpoint 绑定
    # 校验（与 supervisor 的 :model: 段同语义）。
    child_runtimes = {
        spec.definition.name: create_native_agent(
            spec.definition,
            model=None if (subagent_model_configs or {}).get(spec.definition.name) is not None else model,
            model_config=(subagent_model_configs or {}).get(spec.definition.name),
            tools=spec.tools,
            checkpointer=checkpointer,
            revision=(
                f"{revision}:subagent:{spec.definition.name}"
                + (
                    f":model:{model_config_fingerprint(subagent_model_configs[spec.definition.name])}"
                    if (subagent_model_configs or {}).get(spec.definition.name) is not None
                    else ""
                )
            ),
            persistence=persistence,
            resource_budget=resource_budget,
        )
        for spec in subagents
    }
    return GraphRuntime(
        definition,
        model,
        [
            adapt_tool(available[name], registry)
            if name in available
            else adapt_native_subagent(
                next(spec for spec in subagents if spec.definition.name == name),
                child_runtimes[name],
            )
            for name in definition.tools
            if name not in middleware_tool_names
        ],
        checkpointer=checkpointer,
        middleware=middleware,
        hooks=hooks,
        revision=revision,
        persistence=persistence,
        resource_budget=resource_budget,
        # 19/FR-5 子代理级时间旅行：supervisor 持有 delegate 映射，
        # replay_delegate 据此定位子代理 runtime 与其 checkpoint。
        delegates=dict(child_runtimes),
        tool_fingerprint=[
            (
                name,
                available[name].requires_approval,
                available[name].input_schema_override
                if available[name].input_schema_override is not None
                else available[name].input_model.model_json_schema(),
            )
            for name in definition.tools
            if name in available
        ]
        + [
            (
                spec.definition.name,
                "subagent",
                spec.concurrency_mode,
                spec.definition.model_dump(mode="json"),
                [
                    (
                        tool.name,
                        tool.input_schema_override
                        if tool.input_schema_override is not None
                        else tool.input_model.model_json_schema(),
                    )
                    for tool in spec.tools
                ],
            )
            for spec in subagents
        ]
        + [
            (
                tool.name,
                "middleware",
                tool.args_schema.model_json_schema() if getattr(tool, "args_schema", None) is not None else None,
                tool.description,
            )
            for tool in middleware_tools
        ]
        + [
            (item.__class__.__qualname__, getattr(item, "binding_fingerprint", None))
            for item in middleware
            if getattr(item, "binding_fingerprint", None) is not None
        ],
    )
