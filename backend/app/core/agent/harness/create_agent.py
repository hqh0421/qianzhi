"""Agent Harness 主入口。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.core.agent.harness.backends import MockBackend
from app.core.agent.harness.backends.protocol import BackendProtocol
from app.core.agent.harness.middleware import (
    AgentMiddleware,
    FilesystemMiddleware,
    MockBackendMiddleware,
    PatchToolCallsMiddleware,
    SubAgentMiddleware,
)
from app.core.agent.harness.subagent_spec import SubAgentSpec
from app.core.agent.runtime import AgentRuntime
from app.core.agent.subagent import SubAgentDefinition
from app.core.agent.tools.registry import AgentToolDefinition
from app.libs.logging import get_logger
from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunRequest, AgentRuntimeToolConfig

logger = get_logger("agent.harness.create_agent")


def create_agent(
    model: str | None = None,
    tools: Sequence[AgentToolDefinition | dict] | None = None,
    *,
    system_prompt: str | None = None,
    middleware: Sequence[AgentMiddleware] = (),
    subagents: Sequence[SubAgentSpec | dict] | None = None,
    skills: list[str] | None = None,
    memory: list[str] | None = None,
    permissions: list[dict[str, Any]] | None = None,
    backend: BackendProtocol | None = None,
    auto_reset_backend: bool = True,
    interrupt_on: dict[str, bool] | None = None,
    state_schema: type | None = None,
    scenario: str | None = None,
    max_steps: int = 10,
    execution_mode: str = "react",
    name: str | None = None,
) -> "HarnessAgent":
    """创建一个配置好的千智 Agent。

    Args:
        model: 模型标识。为空时使用 runtime 默认模型。
        tools: 附加工具列表，与 backend/middleware 注入的工具合并。
        system_prompt: 系统提示词。
        middleware: 调用方自定义 middleware。
        subagents: 子智能体声明（支持 SubAgentSpec 或 dict）。
        skills: Skill 来源路径列表（当前预留，由 SkillsMiddleware 加载）。
        memory: 记忆文件路径列表（当前预留）。
        permissions: 工具执行权限规则（当前预留）。
        backend: 后端实现；若未提供且传了 scenario，则自动构造 MockBackend。
        interrupt_on: 哪些工具需要人工审批（当前预留）。
        state_schema: 自定义 state schema（当前预留）。
        scenario: 场景名称，等价于 backend=MockBackend(scenario=...)。
        max_steps: 最大步数。
        execution_mode: 执行策略，如 react / plan_and_execute / function_calling。
        name: Agent 名称，用于 trace 和日志。
    """
    if backend is None and scenario:
        backend = MockBackend(scenario=scenario)

    compiled_subagents = _compile_subagents(subagents or ())

    # 默认 middleware 栈
    default_stack: list[AgentMiddleware] = [
        FilesystemMiddleware(),
        PatchToolCallsMiddleware(),
    ]
    if backend is not None:
        default_stack.insert(0, MockBackendMiddleware(backend, auto_reset=auto_reset_backend))
    if compiled_subagents:
        default_stack.append(SubAgentMiddleware(compiled_subagents))

    # user middleware 插入在默认栈之后、tail 之前
    all_middleware = default_stack + list(middleware)

    extra_tools: list[AgentToolDefinition] = []
    for mw in all_middleware:
        if mw.tools:
            extra_tools.extend(mw.tools)
    for raw_tool in tools or ():
        if isinstance(raw_tool, AgentToolDefinition):
            extra_tools.append(raw_tool)
        else:
            logger.warning("dict-style tool definition not yet supported: %s", raw_tool.get("name"))

    return HarnessAgent(
        name=name or "harness-agent",
        model=model,
        system_prompt=system_prompt or "",
        tools=extra_tools,
        subagents=compiled_subagents,
        backend=backend,
        max_steps=max_steps,
        execution_mode=execution_mode,
        middleware=all_middleware,
        memory=memory or [],
        skills=skills or [],
        permissions=permissions or [],
    )


def _compile_subagents(subagents: Sequence[SubAgentSpec | dict]) -> list[SubAgentDefinition]:
    result: list[SubAgentDefinition] = []
    for spec in subagents:
        if isinstance(spec, dict):
            data = spec
        else:
            data = dict(spec)
        tools = data.get("tools") or []
        tool_names: list[str] = []
        for t in tools:
            if isinstance(t, str):
                tool_names.append(t)
            elif isinstance(t, AgentToolDefinition):
                tool_names.append(t.name)
            else:
                logger.warning("Unsupported subagent tool spec: %s", t)
        result.append(
            SubAgentDefinition(
                name=data["name"],
                description=data["description"],
                system_prompt=data["system_prompt"],
                tools=tool_names,
                max_steps=data.get("max_steps", 5),
            )
        )
    return result


class HarnessAgent:
    """Harness 返回的可运行 Agent 包装器。

    直接复用 ``AgentRuntime`` 执行循环，但通过 ``extra_tools`` /
    ``extra_subagents`` 把 backend 和 harness 配置注入 runtime。
    """

    def __init__(
        self,
        *,
        name: str,
        model: str | None,
        system_prompt: str,
        tools: list[AgentToolDefinition],
        subagents: list[SubAgentDefinition],
        backend: BackendProtocol | None,
        max_steps: int,
        execution_mode: str,
        middleware: list[AgentMiddleware],
        memory: list[str],
        skills: list[str],
        permissions: list[dict[str, Any]],
    ) -> None:
        self.name = name
        self.model = model
        self.system_prompt = system_prompt
        self.tools = tools
        self.subagents = subagents
        self.backend = backend
        self.max_steps = max_steps
        self.execution_mode = execution_mode
        self.middleware = middleware
        self.memory = memory
        self.skills = skills
        self.permissions = permissions
        self.runtime = AgentRuntime()

    async def run(
        self,
        messages: Sequence[dict[str, Any] | AgentRuntimeMessage],
        *,
        model_config: Any = None,
        session: Any = None,
        progress_callback: Any = None,
        abort_signal: Any = None,
        **kwargs: Any,
    ) -> Any:
        """运行 agent。"""
        normalized_messages = _normalize_messages(messages, self.system_prompt)
        tool_configs = [AgentRuntimeToolConfig(name=tool.name) for tool in self.tools]
        for sub in self.subagents:
            tool_configs.append(AgentRuntimeToolConfig(name=sub.name))

        # 触发 before_agent hook（当前仅 backend reset）
        for mw in self.middleware:
            await mw.before_agent({}, {"messages": normalized_messages, "step": 0, "tools": [], "extra": {}})

        request = AgentRuntimeRunRequest(
            messages=normalized_messages,
            tools=tool_configs,
            model=self.model,
            max_steps=self.max_steps,
            execution_mode=self.execution_mode,
        )
        return await self.runtime.run(
            request,
            model_config=model_config,
            session=session,
            progress_callback=progress_callback,
            abort_signal=abort_signal,
            extra_tools=self.tools,
            extra_subagents=self.subagents,
            **kwargs,
        )


def _normalize_messages(
    messages: Sequence[dict[str, Any] | AgentRuntimeMessage],
    system_prompt: str,
) -> list[AgentRuntimeMessage]:
    result: list[AgentRuntimeMessage] = []
    if system_prompt:
        result.append(AgentRuntimeMessage(role="system", content=system_prompt))
    for msg in messages:
        if isinstance(msg, AgentRuntimeMessage):
            result.append(msg)
        else:
            role = str(msg.get("role", "user"))
            content = msg.get("content", "")
            result.append(AgentRuntimeMessage(role=role, content=content))
    return result
