"""Evaluator 评估器节点处理器。"""

from __future__ import annotations

import json as _json

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler, coerce_float
from app.core.nodes.utils import render_template


class EvaluatorNodeHandler(BaseNodeHandler):
    node_type = "evaluator"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        content = render_template(config.get("content", ""), context.user_input, context.step_outputs, context.variables)
        if not content:
            content = context.user_input

        metrics_raw = config.get("metrics", "[]")
        try:
            metrics = _json.loads(metrics_raw) if isinstance(metrics_raw, str) else metrics_raw
        except (_json.JSONDecodeError, TypeError):
            metrics = []

        if not content or not content.strip():
            return NodeExecutionResult(status="failed", output="待评估内容为空。", error="Missing content")

        metrics_desc = "\n".join(
            f"- \"{m.get('name', '')}\" ({m.get('range', {}).get('min', 1)}-{m.get('range', {}).get('max', 10)}): {m.get('description', '')}"
            for m in metrics if m.get("name")
        ) if metrics else "无特定指标，自行评估。"

        prompt = f"请按以下指标评估内容并给出评分：\n{metrics_desc}\n\n内容：\n{content}\n\n请以 JSON 格式输出每个指标的分数。"

        model_config = await self._resolve_model(config, context)
        if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
            from app.core.model.openai_provider import create_provider
            provider = create_provider(
                model_config.provider_id, model_config.base_url, model_config.api_key,
                is_full_url=getattr(model_config, "is_full_url", False),
            )
            temperature = coerce_float(config.get("temperature"), 0.3)
            try:
                response = await provider.chat_completion(
                    model=self._resolve_model_name(config, model_config, context.model_config),
                    messages=[{"role": "user", "content": prompt}],
                    temperature=temperature, max_tokens=1024,
                )
                try:
                    scores = _json.loads(response.text)
                except _json.JSONDecodeError:
                    scores = {"raw": response.text}
                return NodeExecutionResult(
                    output=f"## {context.node['title']}\n\n{response.text}",
                    outputs={"output": response.text, "scores": scores},
                )
            except Exception as exc:
                return NodeExecutionResult(status="failed", output=f"评估失败：{str(exc)[:200]}", error=str(exc))

        error = "评估器节点需要可用的大模型配置，当前未配置真实模型，无法评估。"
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
