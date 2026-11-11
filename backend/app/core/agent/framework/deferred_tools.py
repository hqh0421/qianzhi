"""Checkpoint-derived deferred tool visibility for native agents."""

from __future__ import annotations

import json
from collections.abc import Iterable

from app.core.agent.engine import Middleware


class DeferredToolMiddleware(Middleware):
    """Expose only upfront tools until load_tool_detail records exact names."""

    name = "deferred_tools"
    #: Harness 装配层（见 ``harness.stack.LAYER_ORDER``）：决定模型这一轮看得见
    #: 哪些工具，属于结构层。
    harness_layer = "structure"

    def __init__(self, *, upfront_names: Iterable[str], deferred_names: Iterable[str]) -> None:
        self._upfront_names = frozenset(upfront_names)
        self._deferred_names = frozenset(deferred_names)
        overlap = self._upfront_names & self._deferred_names
        if overlap:
            raise ValueError(f"Deferred tools overlap upfront scope: {sorted(overlap)}")

    def _loaded_names(self, messages) -> set[str]:
        loaded = set()
        for message in messages:
            if getattr(message, "type", "") != "tool" or getattr(message, "name", "") != "load_tool_detail":
                continue
            content = getattr(message, "content", "")
            if not isinstance(content, str):
                continue
            try:
                payload = json.loads(content)
            except (TypeError, ValueError):
                continue
            data = payload.get("data") if isinstance(payload, dict) else None
            names = data.get("loadedNames") if isinstance(data, dict) else None
            if isinstance(names, list):
                loaded.update(str(name) for name in names if str(name) in self._deferred_names)
        return loaded

    async def awrap_model_call(self, request, handler):
        visible_names = self._upfront_names | self._loaded_names(request.messages)
        visible_tools = [tool for tool in request.tools if getattr(tool, "name", None) in visible_names]
        return await handler(request.override(tools=visible_tools))
