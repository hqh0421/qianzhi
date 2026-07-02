"""LLM 节点处理器。"""

from __future__ import annotations

import json
from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.utils import render_template


class LlmNodeHandler(BaseNodeHandler):
    node_type = "llm"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        upstream = self.upstream(context)
        model_config = await self._resolve_runtime_model_config(config, context)
        messages = self._build_messages(config, context, upstream)
        temperature = self._coerce_float(config.get("temperature"), getattr(model_config, "temperature", 0.7) if model_config else 0.7)
        max_tokens = self._coerce_int(
            config.get("maxTokens") or config.get("max_tokens"),
            getattr(model_config, "max_tokens", 4096) if model_config else 4096,
        )
        model_name = self._resolve_model_name(config, model_config, context.model_config)
        response_format = self._parse_json_like(config.get("responseFormat") or config.get("response_format"))
        structured_enabled = self._truthy(config.get("structuredOutputEnabled") or config.get("structured_output_enabled"))
        vision_config = config.get("vision") if isinstance(config.get("vision"), dict) else {}
        vision_enabled = self._truthy(config.get("visionEnabled") or vision_config.get("enabled"))

        if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
            from app.core.model.openai_provider import create_provider

            provider = create_provider(
                model_config.provider_id, model_config.base_url, model_config.api_key,
                is_full_url=getattr(model_config, "is_full_url", False),
            )
            try:
                response = await provider.chat_completion(model=model_name, messages=messages, temperature=temperature, max_tokens=max_tokens)
                structured = self._extract_structured_output(response.text, response_format) if structured_enabled else None
                outputs = {
                    "output": response.text, "model": model_name,
                    "tokens": (response.input_tokens or 0) + (response.output_tokens or 0),
                    "inputTokens": response.input_tokens, "outputTokens": response.output_tokens, "structured": structured,
                }
                return NodeExecutionResult(
                    output=response.text,
                    inputs={"displayInputs": context.inputs.get("displayInputs", {}), "messages": messages, "model": model_name, "temperature": temperature, "maxTokens": max_tokens, "context": self._context_snapshot(config), "vision": {"enabled": vision_enabled, "variable": config.get("visionVariable")}},
                    outputs=outputs,
                )
            except Exception as exc:
                message = f"模型调用失败：{str(exc)[:200]}"
                return NodeExecutionResult(status="failed", output=message, error=message)

        prompt = "\n\n".join(message["content"] for message in messages if message.get("content"))
        mock_output = f"## {context.node['title']}\n基于输入生成结果：{upstream or context.user_input}"
        if prompt:
            mock_output += f"\n\n指令：{prompt}"
        structured = self._extract_structured_output(mock_output, response_format) if structured_enabled else None
        estimated_input_tokens = self._estimate_tokens(prompt)
        estimated_output_tokens = self._estimate_tokens(mock_output)
        return NodeExecutionResult(
            output=mock_output,
            inputs={"displayInputs": context.inputs.get("displayInputs", {}), "messages": messages, "model": model_name, "temperature": temperature, "maxTokens": max_tokens, "context": self._context_snapshot(config), "vision": {"enabled": vision_enabled, "variable": config.get("visionVariable")}, **context.inputs},
            outputs={"output": mock_output, "model": model_name, "tokens": estimated_input_tokens + estimated_output_tokens, "inputTokens": estimated_input_tokens, "outputTokens": estimated_output_tokens, "structured": structured},
        )

    def _build_messages(self, config, context, upstream):
        messages = []
        rendered_system = ""
        system_prompt = config.get("systemPrompt")
        if system_prompt:
            rendered_system = render_template(str(system_prompt), context.user_input, context.step_outputs, context.variables)
            messages.insert(0, {"role": "system", "content": rendered_system})
        context_text = self._resolve_context_text(config, context)
        user_parts = [f"用户输入：{context.user_input}"]
        if upstream:
            user_parts.append(f"上游输出：\n{upstream}")
        # 避免上下文内容重复：如果 system prompt 已包含相同内容则跳过
        if context_text and rendered_system and context_text[:80] in rendered_system:
            context_text = ""
        if context_text:
            user_parts.append(f"上下文：\n{context_text}")
        if not messages:
            messages.append({"role": "system", "content": f"你是千智工作流节点「{context.node['title']}」。"})
        messages.append({"role": "user", "content": "\n\n".join(user_parts)})
        return messages

    def _resolve_context_text(self, config, context):
        context_config = config.get("context") if isinstance(config.get("context"), dict) else {}
        enabled = self._truthy(config.get("contextEnabled") or context_config.get("enabled"))
        if not enabled:
            return ""
        selector = config.get("contextVariable") or context_config.get("variable_selector") or ""
        if isinstance(selector, list):
            selector = ".".join(str(item) for item in selector if item)
        return render_template(str(selector), context.user_input, context.step_outputs, context.variables).strip()

    def _context_snapshot(self, config):
        context_config = config.get("context") if isinstance(config.get("context"), dict) else {}
        return {"enabled": self._truthy(config.get("contextEnabled") or context_config.get("enabled")), "variable": config.get("contextVariable") or context_config.get("variable_selector")}

    async def _resolve_runtime_model_config(self, config, context):
        raw_model = config.get("model")
        if not raw_model or not context.session:
            return context.model_config
        if isinstance(raw_model, dict):
            raw_model = raw_model.get("id") or raw_model.get("configId") or raw_model.get("modelConfigId")
        if not isinstance(raw_model, str) or not raw_model.strip():
            return context.model_config
        from app.services.model_service import ModelConfigService
        selected = await ModelConfigService(context.session).get_config_by_id(raw_model.strip(), "llm")
        return selected or context.model_config

    def _resolve_model_name(self, config, model_config, fallback_model_config=None):
        raw_model = config.get("model")
        if model_config and raw_model and getattr(model_config, "id", None) == raw_model:
            return str(getattr(model_config, "model", "mock"))
        if isinstance(raw_model, dict):
            return str(raw_model.get("name") or raw_model.get("model") or getattr(model_config, "model", "mock"))
        if raw_model and not (model_config and getattr(model_config, "id", None) == raw_model):
            return str(raw_model)
        return str(getattr(model_config, "model", getattr(fallback_model_config, "model", "mock") if fallback_model_config else "mock"))

    def _parse_json_like(self, value):
        if isinstance(value, str) and value.strip():
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return None
        return value if isinstance(value, (dict, list)) else None

    def _extract_structured_output(self, text, schema):
        if not schema:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return None

    def _truthy(self, value):
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.lower() in {"1", "true", "yes", "on", "enabled"}
        return bool(value)

    def _coerce_float(self, value, fallback):
        try:
            return float(value)
        except (TypeError, ValueError):
            return fallback

    def _coerce_int(self, value, fallback):
        try:
            return int(value)
        except (TypeError, ValueError):
            return fallback

    def _estimate_tokens(self, text):
        return max(1, len(text or "") // 3)
