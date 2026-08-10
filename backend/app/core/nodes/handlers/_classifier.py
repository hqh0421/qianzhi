"""Classifier 节点处理器。"""

from __future__ import annotations

import re
from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
from app.core.nodes.handlers._router import RouterNodeHandler
from app.core.nodes.utils import render_template


class ClassifierNodeHandler(BaseNodeHandler):
    node_type = "classifier"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        categories = config.get("classes") or config.get("categories") or []
        text = render_template(config.get("text", ""), context.user_input, context.step_outputs, context.variables)
        text = text or self.upstream(context) or context.user_input
        if not isinstance(categories, list) or not categories:
            message = "分类器节点必须配置 categories/classes。"
            return NodeExecutionResult(status="failed", output=message, error=message, inputs=context.inputs)

        selected = await self._classify_with_model(str(text), categories, config, context)
        if selected is None:
            selected = self._select_category(str(text), categories)
        label = selected.get("name") or selected.get("label") or selected.get("id") or "未知"
        score = selected.get("_score", 0)
        handle = str(selected.get("id") or selected.get("name") or selected.get("label") or "label")
        output = f"分类结果：{label}"
        return NodeExecutionResult(
            output=output,
            selected_handles={handle},
            inputs=context.inputs,
            outputs={"label": label, "class": label, "score": score, "selected": selected},
        )

    async def _classify_with_model(
        self, text: str, categories: list[Any], config: dict[str, Any], context: NodeExecutionContext,
    ) -> dict[str, Any] | None:
        router = RouterNodeHandler()
        model_config = await router._resolve_model(config, context)
        if not model_config or model_config.provider_id == "mock" or not model_config.api_key.strip():
            return None
        from app.core.model.openai_provider import create_provider

        provider = create_provider(
            model_config.provider_id,
            model_config.base_url,
            model_config.api_key,
            is_full_url=getattr(model_config, "is_full_url", False),
        )
        prompt = self._build_classification_prompt(str(config.get("prompt") or ""), categories)
        try:
            response = await provider.chat_completion(
                model=router._resolve_model_name(config, model_config, context.model_config),
                messages=[{"role": "system", "content": prompt}, {"role": "user", "content": text}],
                temperature=float(config.get("temperature") or 0.1),
                max_tokens=128,
            )
        except Exception:
            return None
        category_id = router._match_route_id(response.text.strip(), categories)
        if category_id is None:
            return None
        selected = next(
            (item for item in categories if isinstance(item, dict) and str(item.get("id")) == category_id),
            None,
        )
        return {**selected, "_score": 1.0, "_source": "model"} if selected else None

    def _build_classification_prompt(self, prompt: str, categories: list[Any]) -> str:
        lines = [prompt or "根据用户输入选择最匹配的分类。", "", "只能回复以下分类 ID 之一，不要附加解释："]
        for item in categories:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            description = item.get("description") or item.get("name") or ""
            lines.append(f"- {item['id']}：{description}" if description else f"- {item['id']}")
        return "\n".join(lines)

    def _select_category(self, text: str, categories: list[Any]) -> dict[str, Any]:
        text_lower = text.lower()
        best: dict[str, Any] | None = None
        best_score = -1
        for raw in categories:
            if not isinstance(raw, dict):
                continue
            keywords = raw.get("keywords") or raw.get("examples") or []
            if isinstance(keywords, str):
                keywords = [keywords]
            candidates = [
                str(raw.get("name") or ""),
                str(raw.get("label") or ""),
                str(raw.get("description") or ""),
                *[str(item) for item in keywords],
            ]
            score = 0
            for candidate in candidates:
                token = candidate.strip().lower()
                if token and token in text_lower:
                    score += max(1, len(token))
            pattern = raw.get("pattern") or raw.get("regex")
            if pattern:
                try:
                    if re.search(str(pattern), text, re.IGNORECASE):
                        score += 100
                except re.error:
                    pass
            if score > best_score:
                best = {**raw, "_score": score}
                best_score = score
        if best is not None:
            return best
        fallback = categories[0] if isinstance(categories[0], dict) else {"name": str(categories[0])}
        return {**fallback, "_score": 0}
