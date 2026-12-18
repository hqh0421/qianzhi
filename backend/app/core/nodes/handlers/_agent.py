"""Agent 节点处理器。"""

from __future__ import annotations

from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.utils import get_upstream_output, render_template
from app.schemas.agent_runtime import AgentRuntimeMessage, AgentRuntimeToolConfig
from app.services.agent_profiles.super_agent_profile import (
    build_default_super_agent_system_prompt,
    build_default_super_agent_tool_configs,
)


class AgentNodeHandler:
    node_type = "agent"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        from app.core.agent.subagent import run_subagent
        from app.services.agent_definition_resolver import AgentDefinitionResolver
        from app.services.workspace_agent_tool_registry import load_workspace_agent_tool_registry

        config = context.node.get("config", {}) or {}
        upstream = get_upstream_output(context.node["id"], context.step_outputs, context.workflow.get("edges", []))
        if isinstance(context.inputs.get("resolvedConfig"), dict):
            config = context.inputs["resolvedConfig"]
        if isinstance(context.inputs.get("upstreamOutput"), str):
            upstream = context.inputs["upstreamOutput"]
        workflow_id = str(context.workflow.get("id") or context.workflow.get("workflowId") or "")

        # 读取 conversationId（3 种记忆模式都需要）
        conversation_id = config.get("conversationId") or config.get("conversation_id")

        resolved = await AgentDefinitionResolver(context.session).resolve(
            workspace_id=context.workspace_id,
            config=config,
        )
        registry = await load_workspace_agent_tool_registry(
            session=context.session,
            workspace_id=context.workspace_id,
            actor_user_id=context.actor_user_id,
            resolved=resolved,
        )
        allowed_tools = set(resolved.definition.tools)
        child_registry = registry.filtered(allowed_tools)
        task = upstream or context.user_input
        if isinstance(config.get("messages"), list):
            user_messages = [
                render_template(str(item.get("content") or ""), context.user_input, context.step_outputs, context.variables)
                for item in config["messages"]
                if isinstance(item, dict) and item.get("role") == "user" and item.get("content")
            ]
            if user_messages:
                task = user_messages[-1]
        result = await run_subagent(
            resolved.definition,
            task,
            tool_registry=child_registry,
            model_name=context.model_config.model if context.model_config else str(config.get("model") or "mock-agent"),
            model_config=context.model_config,
            workflow_id=workflow_id or None,
            workspace_id=context.workspace_id,
            session=context.session,
            approval_mode="full_access" if context.workflow_approval_granted else "risk_only",
            allow_full_access=bool(context.workflow_approval_granted),
            resume_snapshot=context.inputs.get("agentResumeSnapshot") if isinstance(context.inputs.get("agentResumeSnapshot"), dict) else None,
            approved_tool_call_keys={str(context.inputs.get("approvedAgentToolKey"))}
            if context.workflow_approval_granted and context.inputs.get("approvedAgentToolKey") else None,
        )
        status = "succeeded" if result.ok else "failed"
        outputs: dict[str, Any] = {
            "output": result.content,
            "model": context.model_config.model if context.model_config else str(config.get("model") or "mock-agent"),
            "tokens": result.tokens,
            "toolCalls": result.tool_calls,
            "errors": result.errors,
            "agentSource": resolved.source,
            "agentId": resolved.agent_id,
            "agentRevision": resolved.revision,
            "approvalRequired": result.approval_required,
            "approvalRequests": result.approval_requests,
            "resumeSnapshot": result.resume_snapshot,
        }
        return NodeExecutionResult(
            status=status,
            output=result.content,
            inputs={
                "task": task,
                "tools": sorted(allowed_tools),
                "workflowId": workflow_id or None,
                "agentMode": config.get("agentMode") or "inline_agent",
                "agentId": resolved.agent_id,
                "agentRevision": resolved.revision,
                "conversationId": conversation_id,
                "upstream": upstream,
                **context.inputs,
            },
            outputs=outputs,
            error="; ".join(result.errors) if result.errors else None,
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
