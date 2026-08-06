"""Generic tool node handler backed by the unified agent tool registry."""

from __future__ import annotations

import json
from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler


class ToolNodeHandler(BaseNodeHandler):
    node_type = "tool"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        from app.core.agent.dynamic_tools.registry_provider import load_agent_tool_registry

        config = self.resolved_config(context)
        tool_name = str(config.get("tool") or config.get("toolName") or "").strip()
        if not tool_name:
            error = "工具节点必须配置 tool/toolName。"
            return NodeExecutionResult(status="failed", output=error, error=error, inputs=context.inputs)

        payload = self._build_payload(config, context)
        # Workspace ownership is trusted execution context, never model/node config.
        workspace_id = context.workspace_id
        registry = await load_agent_tool_registry(
            session=context.session,
            workspace_id=workspace_id,
            actor_user_id=context.actor_user_id,
        )
        definition = registry.get(tool_name)
        if definition is not None:
            from app.core.agent.tools.payload_normalization import normalize_payload_for_input_model

            payload = normalize_payload_for_input_model(payload, definition.input_model)
        if definition and definition.params.get("approvalMode") == "always" and not context.workflow_approval_granted:
            error = "该集成写动作需要用户审批，当前不能从工作流工具节点直接执行。"
            return NodeExecutionResult(
                status="failed",
                output=error,
                error=error,
                inputs=context.inputs,
            )
        # Trusted identity must bypass user-configured payload validation.  This
        # fixes every OAuth integration (Gmail, Feishu and DingTalk) whose
        # public Pydantic input model correctly rejects unknown fields.
        runtime_context = {"actor_user_id": context.actor_user_id} if context.actor_user_id else None
        result = await registry.execute(
            tool_name,
            payload,
            session=context.session,
            runtime_context=runtime_context,
        )
        output = result.summary
        if result.data:
            output += "\n\n```json\n" + json.dumps(result.data, ensure_ascii=False, indent=2, default=str)[:4000] + "\n```"
        return NodeExecutionResult(
            status="succeeded" if result.ok else "failed",
            output=output,
            inputs=context.inputs,
            outputs=result.to_dict(),
            error=None if result.ok else "; ".join(result.errors or []),
        )

    def _build_payload(self, config: dict[str, Any], context: NodeExecutionContext) -> dict[str, Any]:
        explicit = config.get("payload")
        if isinstance(explicit, dict) and explicit:
            return explicit
        if isinstance(config.get("params"), dict):
            return dict(config["params"])
        upstream = context.inputs.get("ports", {}).get("input")
        if isinstance(upstream, dict):
            return upstream
        return {"input": self.upstream(context) or context.user_input}
