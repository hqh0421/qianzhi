"""Router 智能路由节点处理器。"""

from __future__ import annotations

from typing import Any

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

        routes = self._routes_from_config(config)
        model_config = await self._resolve_model(config, context)
        if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
            from app.core.model.openai_provider import create_provider
            provider = create_provider(
                model_config.provider_id, model_config.base_url, model_config.api_key,
                is_full_url=getattr(model_config, "is_full_url", False),
            )
            messages = [
                {"role": "system", "content": self._build_system_prompt(system_prompt, routes)},
                {"role": "user", "content": context.user_input},
            ]
            temperature = coerce_float(config.get("temperature"), 0.3)
            try:
                response = await provider.chat_completion(
                    model=self._resolve_model_name(config, model_config, context.model_config),
                    messages=messages, temperature=temperature, max_tokens=256,
                )
                selected = response.text.strip()
                route_id = self._match_route_id(selected, routes)
                selected_handles = {f"router-{route_id}"} if route_id else None
                return NodeExecutionResult(
                    output=f"## {context.node['title']}\n\n路由选择：{selected}",
                    selected_handles=selected_handles,
                    outputs={"selectedPath": selected, "output": response.text},
                )
            except Exception as exc:
                return NodeExecutionResult(status="failed", output=f"路由失败：{str(exc)[:200]}", error=str(exc))

        error = "路由节点需要可用的大模型配置，当前未配置真实模型，无法做路由判断。"
        return NodeExecutionResult(status="failed", output=error, error=error, inputs=context.inputs)

    def _routes_from_config(self, config: dict[str, Any]) -> list[dict[str, Any]]:
        import json

        routes = config.get("routes")
        if isinstance(routes, str):
            try:
                routes = json.loads(routes)
            except ValueError:
                return []
        if not isinstance(routes, list):
            return []
        return [r for r in routes if isinstance(r, dict) and r.get("id")]

    def _build_system_prompt(self, system_prompt: str, routes: list[dict[str, Any]]) -> str:
        """声明可用分支 id，约束模型只回复其中之一，便于稳定匹配 selected_handles。"""
        base = system_prompt or "分析输入并选择最佳分支。回复分支 ID。"
        if not routes:
            return base
        lines = [base, "", "只能从以下分支 ID 中选择一个，仅回复该 ID，不要附加其他内容："]
        for route in routes:
            rid = str(route.get("id"))
            desc = route.get("description") or route.get("name") or ""
            lines.append(f"- {rid}：{desc}" if desc else f"- {rid}")
        return "\n".join(lines)

    def _match_route_id(self, selected: str, routes: list[dict[str, Any]]) -> str | None:
        """把模型回复匹配到已声明的 route id；无 routes 时不匹配（退化为直通）。"""
        if not routes or not selected:
            return None
        text = selected.strip()
        # 精确 id 优先，再尝试 name 包含，最后宽松匹配 id 子串。
        for route in routes:
            if str(route.get("id")) == text:
                return str(route["id"])
        lowered = text.lower()
        for route in routes:
            name = str(route.get("name") or "")
            if name and name in text:
                return str(route["id"])
        for route in routes:
            rid = str(route.get("id"))
            if rid.lower() in lowered:
                return rid
        return None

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
