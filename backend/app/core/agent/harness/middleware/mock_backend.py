"""MockBackend middleware：把 mock-server 路由注入为 agent 工具。"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.core.agent.harness.backends.protocol import BackendProtocol
from app.core.agent.harness.middleware.base import AgentMiddleware
from app.core.agent.tools.registry import AgentToolDefinition


class MockBackendMiddleware(AgentMiddleware):
    """包装一个 BackendProtocol，在 agent 启动前贡献其工具。"""

    name = "mock_backend"

    def __init__(self, backend: BackendProtocol, *, auto_reset: bool = True) -> None:
        self.backend = backend
        self.auto_reset = auto_reset
        self.tools: list[AgentToolDefinition] = backend.list_tools()
        self.configuration_key = hashlib.sha256(json.dumps({
            "backend": type(backend).__qualname__, "base_url": getattr(backend, "base_url", None),
            "scenario": getattr(backend, "scenario", None), "auto_reset": auto_reset,
            "tools": [(t.name, t.params, t.requires_approval) for t in self.tools],
        }, sort_keys=True).encode()).hexdigest()

    async def before_agent(
        self,
        context: dict[str, Any],
        state: dict[str, Any],
    ) -> dict[str, Any]:
        if self.auto_reset and not context.get("resuming") and not context.get("parent_run_id"):
            self.backend.reset()
        return state
