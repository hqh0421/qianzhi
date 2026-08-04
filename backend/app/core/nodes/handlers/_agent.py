"""Agent 节点处理器。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.utils import get_upstream_output, render_template
from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeRunRequest, AgentRuntimeToolConfig
from app.services.agent_profiles.super_agent_profile import (
    build_default_super_agent_system_prompt,
    build_default_super_agent_tool_configs,
)

if TYPE_CHECKING:
    from app.core.agent.runtime import AgentRuntime


class AgentNodeHandler:
    node_type = "agent"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        from app.core.agent.runtime import AgentRuntime

        config = context.node.get("config", {}) or {}
        upstream = get_upstream_output(context.node["id"], context.step_outputs, context.workflow.get("edges", []))
        if isinstance(context.inputs.get("resolvedConfig"), dict):
            config = context.inputs["resolvedConfig"]
        if isinstance(context.inputs.get("upstreamOutput"), str):
            upstream = context.inputs["upstreamOutput"]
        workflow_id = str(context.workflow.get("id") or context.workflow.get("workflowId") or "")

        # 读取 conversationId（3 种记忆模式都需要）
        conversation_id = config.get("conversationId") or config.get("conversation_id")

        request = AgentRuntimeRunRequest(
            messages=self._build_messages(config, context),
            tools=self._build_tools(config),
            workflowId=workflow_id or None,
            workspaceId=context.workspace_id,
            conversationId=conversation_id,
            model=config.get("model") or None,
            maxSteps=int(config.get("maxSteps") or config.get("max_steps") or 5),
            responseFormat=config.get("responseFormat") or config.get("response_format"),
            reasoningEffort=config.get("reasoningEffort") or config.get("reasoning_effort"),
            verbosity=config.get("verbosity") or None,
            thinkingLevel=config.get("thinkingLevel") or config.get("thinking_level"),
            previousInteractionId=config.get("previousInteractionId") or config.get("previous_interaction_id"),
            temperature=float(config.get("temperature")) if config.get("temperature") is not None else None,
            memoryType=config.get("memoryType") or config.get("memory_type"),
            slidingWindowSize=int(config.get("slidingWindowSize")) if config.get("slidingWindowSize") else None,
            slidingWindowTokens=int(config.get("slidingWindowTokens")) if config.get("slidingWindowTokens") else None,
            executionMode=config.get("executionMode") or config.get("execution_mode") or "function_calling",
        )
        response = await AgentRuntime().run(
            request,
            model_config=context.model_config,
            session=context.session,
            trusted_actor_id=context.actor_user_id,
        )

        tool_calls = [call.model_dump(by_alias=True) for call in response.tool_calls]
        outputs: dict[str, Any] = {
            "output": response.content,
            "model": response.model,
            "tokens": response.tokens,
            "toolCalls": tool_calls,
            "structured": response.structured,
            "errors": response.errors,
        }
        return NodeExecutionResult(
            status=response.status,
            output=response.content,
            inputs={
                "messages": [message.model_dump() for message in request.messages],
                "tools": [tool.model_dump(by_alias=True) for tool in request.tools],
                "workflowId": request.workflow_id,
                "reasoningEffort": request.reasoning_effort,
                "verbosity": request.verbosity,
                "thinkingLevel": request.thinking_level,
                "previousInteractionId": request.previous_interaction_id,
                "upstream": upstream,
                **context.inputs,
            },
            outputs=outputs,
            error="; ".join(response.errors) if response.errors else None,
        )

    def _build_messages(
        self,
        config: dict[str, Any],
        context: NodeExecutionContext,
    ) -> list[AgentRuntimeMessage]:
        messages: list[AgentRuntimeMessage] = []

        # 1. 尝试读取 Sim 风格的 messages 数组
        raw_messages = config.get("messages") or []
        if isinstance(raw_messages, list):
            for item in raw_messages:
                if isinstance(item, dict):
                    role = str(item.get("role") or "user")
                    content = render_template(str(item.get("content") or ""), context.user_input, context.step_outputs, context.variables)
                    if role in {"system", "user", "assistant", "tool"} and content:
                        messages.append(AgentRuntimeMessage(role=role, content=content))
        elif isinstance(raw_messages, str) and raw_messages.strip():
            messages.append(
                AgentRuntimeMessage(
                    role="user",
                    content=render_template(raw_messages, context.user_input, context.step_outputs, context.variables),
                )
            )

        # 2. 兼容前端 instruction 字段（转为 system 消息）
        instruction = config.get("instruction")
        if instruction and not messages:
            messages.insert(
                0,
                AgentRuntimeMessage(
                    role="system",
                    content=render_template(str(instruction), context.user_input, context.step_outputs, context.variables),
                ),
            )

        # 3. 兼容 prompt 字段（插入为 system 消息）
        prompt = config.get("prompt")
        if prompt:
            messages.insert(
                0,
                AgentRuntimeMessage(
                    role="system",
                    content=render_template(str(prompt), context.user_input, context.step_outputs, context.variables),
                ),
            )
        if not messages:
            messages.append(
                AgentRuntimeMessage(
                    role="system",
                    content=(
                        build_default_super_agent_system_prompt()
                        + "\n当前运行位置：工作流中的 agent 节点。"
                        + f"\n当前节点: {context.node.get('title') or context.node['id']}"
                    ),
                )
            )

        # 只在没有显式用户消息时，才追加用户输入（不自动追加上游输出）
        has_user_msg = any(m.role == "user" for m in messages)
        if not has_user_msg:
            messages.append(AgentRuntimeMessage(role="user", content=context.user_input))
        return messages

    def _build_tools(self, config: dict[str, Any]) -> list[AgentRuntimeToolConfig]:
        raw_tools = config.get("tools") or []
        tools: list[AgentRuntimeToolConfig] = []
        if not isinstance(raw_tools, list):
            return build_default_super_agent_tool_configs()
        for item in raw_tools:
            if isinstance(item, str):
                tools.append(AgentRuntimeToolConfig(name=item, params={}, usageControl="auto"))
                continue
            if not isinstance(item, dict):
                continue
            name = item.get("name") or item.get("tool") or item.get("id")
            if not name:
                continue
            params = item.get("params") or item.get("arguments") or {}
            if not isinstance(params, dict):
                params = {}
            tools.append(
                AgentRuntimeToolConfig(
                    name=str(name),
                    params=params,
                    usageControl=str(item.get("usageControl") or item.get("usage_control") or "auto"),
                )
            )
        return tools or build_default_super_agent_tool_configs()
