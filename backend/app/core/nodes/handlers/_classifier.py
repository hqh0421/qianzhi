"""Classifier 节点处理器。"""

from __future__ import annotations

import re
from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.handlers._base import BaseNodeHandler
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
