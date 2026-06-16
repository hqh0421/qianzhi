"""Minimal Agent runtime with ToolRegistry integration."""

from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.tools import create_default_agent_tool_registry
from app.core.model.openai_provider import create_provider
from app.libs.logging import get_logger
from app.schemas.agent_runtime import AgentRuntimeRunRequest, AgentRuntimeRunResponse, AgentRuntimeToolCall

logger = get_logger("agent.runtime")


class AgentRuntime:
    """Runs a compact agent loop: model response plus bounded tool execution."""

    async def run(
        self,
        request: AgentRuntimeRunRequest,
        *,
        model_config=None,
        session: AsyncSession | None = None,
    ) -> AgentRuntimeRunResponse:
        model_name = request.model or (model_config.model if model_config else "mock-agent")
        messages = [message.model_dump() for message in request.messages]
        content, tokens = await self._call_model(messages, model_name, model_config)
        tool_call_specs = self._collect_tool_calls(content, request)

        registry = create_default_agent_tool_registry()
        tool_calls: list[AgentRuntimeToolCall] = []
        errors: list[str] = []
        for spec in tool_call_specs[: request.max_steps]:
            name = str(spec.get("name") or "")
            arguments = spec.get("arguments") or spec.get("params") or {}
            if request.workflow_id and "workflowId" not in arguments and "workflow_id" not in arguments:
                arguments["workflowId"] = request.workflow_id
            result = await registry.execute(name, arguments, session=session)
            result_dict = result.to_dict()
            tool_calls.append(AgentRuntimeToolCall(name=name, arguments=arguments, result=result_dict))
            if not result.ok:
                errors.extend(result.errors or [result.summary])
                break

        structured = self._extract_structured(content)
        if tool_calls and "toolCalls" not in structured:
            structured["toolCalls"] = [call.model_dump(by_alias=True) for call in tool_calls]
        status = "failed" if errors else "succeeded"
        summary = content.strip() or self._fallback_content(tool_calls, errors)
        return AgentRuntimeRunResponse(
            content=summary,
            status=status,
            model=model_name,
            tokens=tokens,
            toolCalls=tool_calls,
            structured=structured,
            errors=errors,
        )

    async def _call_model(self, messages: list[dict[str, str]], model_name: str, model_config) -> tuple[str, dict[str, int]]:
        if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
            provider = create_provider(model_config.provider_id, model_config.base_url, model_config.api_key)
            response = await provider.chat_completion(
                model=model_name,
                messages=messages,
                temperature=model_config.temperature,
                max_tokens=model_config.max_tokens,
            )
            return response.text, {
                "prompt": response.input_tokens,
                "completion": response.output_tokens,
                "total": response.input_tokens + response.output_tokens,
            }

        provider = create_provider("mock", "local://mock", "")
        response = await provider.chat_completion(model=model_name, messages=messages)
        return response.text, {
            "prompt": response.input_tokens,
            "completion": response.output_tokens,
            "total": response.input_tokens + response.output_tokens,
        }

    def _collect_tool_calls(self, content: str, request: AgentRuntimeRunRequest) -> list[dict[str, Any]]:
        calls: list[dict[str, Any]] = []
        parsed = self._extract_json(content)
        if isinstance(parsed, dict):
            raw_calls = parsed.get("toolCalls") or parsed.get("tool_calls") or []
            if isinstance(raw_calls, list):
                for item in raw_calls:
                    if isinstance(item, dict) and item.get("name"):
                        calls.append(item)

        configured_calls = []
        for tool in request.tools:
            if tool.usage_control == "none":
                continue
            configured_calls.append({"name": tool.name, "arguments": dict(tool.params)})

        # Explicit tool configuration is deterministic and wins for MVP tests.
        return configured_calls or calls

    def _extract_structured(self, content: str) -> dict[str, Any]:
        parsed = self._extract_json(content)
        return parsed if isinstance(parsed, dict) else {}

    def _extract_json(self, content: str) -> Any | None:
        stripped = content.strip()
        if not stripped:
            return None
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            pass
        match = re.search(r"\{.*\}", stripped, flags=re.DOTALL)
        if not match:
            return None
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return None

    def _fallback_content(self, tool_calls: list[AgentRuntimeToolCall], errors: list[str]) -> str:
        if errors:
            return errors[0]
        if not tool_calls:
            return "Agent run completed."
        names = ", ".join(call.name for call in tool_calls)
        return f"Agent executed tools: {names}"
