"""Router 智能路由节点处理器。"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler, coerce_float


class RouterNodeHandler(BaseNodeHandler):
    node_type = "router"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        from app.core.nodes.utils import render_template
        system_prompt = render_template(
            config.get("systemPrompt", ""), context.user_input, context.step_outputs, context.variables
        )

        model_config = await self._resolve_model(config, context)
        if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
            from app.core.model.openai_provider import create_provider
            provider = create_provider(
                model_config.provider_id, model_config.base_url, model_config.api_key,
                is_full_url=getattr(model_config, "is_full_url", False),
            )
            messages = [
                {"role": "system", "content": system_prompt or "分析输入并选择最佳分支。回复分支 ID。"},
                {"role": "user", "content": context.user_input},
            ]
            temperature = coerce_float(config.get("temperature"), 0.3)
            try:
                response = await provider.chat_completion(
                    model=self._resolve_model_name(config, model_config, context.model_config),
                    messages=messages, temperature=temperature, max_tokens=256,
                )
                selected = response.text.strip()
                return NodeExecutionResult(
                    output=f"## {context.node['title']}\n\n路由选择：{selected}",
                    outputs={"selectedPath": selected, "output": response.text},
                )
            except Exception as exc:
                return NodeExecutionResult(status="failed", output=f"路由失败：{str(exc)[:200]}", error=str(exc))

        error = "路由节点需要可用的大模型配置，当前未配置真实模型，无法做路由判断。"
        return NodeExecutionResult(status="failed", output=error, error=error, inputs=context.inputs)

    async def _resolve_model(self, config, context):
        raw_model = config.get("model")
        if not raw_model or not context.session:
            return context.model_config
        if isinstance(raw_model, dict):
            raw_model = raw_model.get("id") or raw_model.get("configId")
        if not isinstance(raw_model, str) or not raw_model.strip():
            return context.model_config
        from app.services.model_service import ModelConfigService
        selected = await ModelConfigService(context.session).get_config_by_id(
            raw_model.strip(), context.workspace_id, "llm"
        )
        return selected or context.model_config

    def _resolve_model_name(self, config, model_config, fallback=None):
        raw = config.get("model")
        if isinstance(raw, dict):
            raw_id = raw.get("id") or raw.get("configId") or raw.get("modelConfigId")
            if model_config and raw_id and getattr(model_config, "id", None) == raw_id:
                return str(getattr(model_config, "model", "mock"))
            return str(raw.get("name") or raw.get("model") or getattr(model_config, "model", "mock"))
        if raw and not model_config:
            return str(raw)
        return str(getattr(model_config, "model", getattr(fallback, "model", "mock") if fallback else "mock"))
