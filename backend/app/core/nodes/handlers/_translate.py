"""Translate 翻译节点处理器。"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import render_template


class TranslateNodeHandler(BaseNodeHandler):
    node_type = "translate"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        text = render_template(config.get("text", ""), context.user_input, context.step_outputs, context.variables)
        if not text:
            text = context.user_input
        target_language = config.get("targetLanguage", "英语")
        if not text or not text.strip():
            return NodeExecutionResult(status="failed", output="待翻译文本为空。", error="Missing text")

        prompt = f"将以下文本翻译为{target_language}。只输出翻译结果，不要任何解释。\n\n{text}"
        model_config = await self._resolve_model(config, context)
        if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
            from app.core.model.openai_provider import create_provider
            provider = create_provider(
                model_config.provider_id, model_config.base_url, model_config.api_key,
                is_full_url=getattr(model_config, "is_full_url", False),
            )
            try:
                response = await provider.chat_completion(
                    model=self._resolve_model_name(config, model_config, context.model_config),
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.3, max_tokens=4096,
                )
                return NodeExecutionResult(
                    output=f"## {context.node['title']}\n\n{response.text}",
                    outputs={"output": response.text, "model": self._resolve_model_name(config, model_config, context.model_config)},
                )
            except Exception as exc:
                return NodeExecutionResult(status="failed", output=f"翻译失败：{str(exc)[:200]}", error=str(exc))

        error = "翻译节点需要可用的大模型配置，当前未配置真实模型，无法翻译。"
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
