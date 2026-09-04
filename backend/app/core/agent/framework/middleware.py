"""Trusted extension protocol. Runtime owns invocation and authorization."""

from __future__ import annotations

from typing import Any


class AgentMiddleware:
    name = ""
    tools: list[Any] | None = None
    state_schema: type | None = None

    async def before_agent(self, context: dict, state: dict) -> dict:
        return state

    async def on_model_request(self, context: dict, request: dict) -> dict:
        return request

    async def on_model_response(self, context: dict, response: dict) -> dict:
        return response

    async def before_tool_execution(self, context: dict, tool_call: dict) -> None:
        """Observe or reject before effects; mutating this copy has no effect."""

    async def on_tool_execution(self, context: dict, tool_call: dict, result: dict) -> dict:
        return result

    async def after_agent(self, context: dict, state: dict, result: dict) -> dict:
        return result
