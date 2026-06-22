"""LLM providers built on official OpenAI / Anthropic SDKs."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import httpx
from anthropic import AsyncAnthropic
from openai import AsyncOpenAI

from app.core.model.auth import mask_api_key, normalize_api_key
from app.core.model.provider import ModelResponse
from app.libs.logging import get_logger

logger = get_logger("model.openai")


class OpenAICompatibleProvider:
    """OpenAI SDK provider for OpenAI-compatible APIs."""

    def __init__(self, base_url: str, api_key: str, is_full_url: bool = False):
        self.base_url = base_url.rstrip("/")
        self.is_full_url = is_full_url
        self.api_key = normalize_api_key(api_key)
        kwargs: dict[str, Any] = {"api_key": self.api_key}
        if self.base_url and not self.is_full_url:
            kwargs["base_url"] = self.base_url
        self.client = AsyncOpenAI(**kwargs)

    async def chat_completion(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 80000,
        tools: Optional[List[Dict]] = None,
    ) -> ModelResponse:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_completion_tokens": max_tokens,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "required"

        logger.info(
            "OpenAI-compatible call: baseUrl=%s model=%s msgs=%d temp=%.1f maxTokens=%d apiKey=%s",
            self.base_url,
            model,
            len(messages),
            temperature,
            max_tokens,
            mask_api_key(self.api_key),
        )

        if self.is_full_url:
            response_payload = await self._request_full_url(payload)
            message = response_payload.get("choices", [{}])[0].get("message", {})
            content = message.get("content", "") or ""
            usage = response_payload.get("usage", {})
            input_tokens = usage.get("prompt_tokens", 0)
            output_tokens = usage.get("completion_tokens", 0)
            tool_calls = self._extract_openai_tool_calls(message.get("tool_calls"))
        else:
            response = await self.client.chat.completions.create(**payload)
            message = response.choices[0].message if response.choices else None
            content = message.content or "" if message else ""
            usage = response.usage
            input_tokens = usage.prompt_tokens if usage else 0
            output_tokens = usage.completion_tokens if usage else 0
            tool_calls = None
            if message and message.tool_calls:
                tool_calls = []
                for tc in message.tool_calls:
                    args_str = tc.function.arguments or "{}"
                    try:
                        args = json.loads(args_str)
                    except Exception:
                        args = {}
                    tool_calls.append({
                        "id": tc.id,
                        "name": tc.function.name,
                        "arguments": args,
                    })

        logger.info("OpenAI-compatible call done: model=%s inputTokens=%d outputTokens=%d toolCalls=%d", model, input_tokens, output_tokens, len(tool_calls or []))

        return ModelResponse(
            text=content,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_cents=None,
            tool_calls=tool_calls,
        )

    async def _request_full_url(self, payload: dict[str, Any]) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=10.0)) as client:
            response = await client.post(self.base_url, json=payload, headers=headers)
            response.raise_for_status()
            return response.json()

    def _extract_openai_tool_calls(self, raw_tool_calls: Any) -> list[dict[str, Any]] | None:
        if not isinstance(raw_tool_calls, list):
            return None
        tool_calls = []
        for tc in raw_tool_calls:
            fn = tc.get("function", {}) if isinstance(tc, dict) else {}
            args_str = fn.get("arguments", "{}")
            try:
                args = json.loads(args_str)
            except Exception:
                args = {}
            tool_calls.append({
                "id": tc.get("id", ""),
                "name": fn.get("name", ""),
                "arguments": args,
            })
        return tool_calls


class AnthropicProvider:
    """Anthropic official SDK provider."""

    def __init__(self, base_url: str, api_key: str, is_full_url: bool = False):
        self.base_url = base_url.rstrip("/")
        self.is_full_url = is_full_url
        self.api_key = normalize_api_key(api_key)
        kwargs: dict[str, Any] = {"api_key": self.api_key}
        if self.base_url and not self.is_full_url:
            kwargs["base_url"] = self.base_url
        self.client = AsyncAnthropic(**kwargs)

    async def chat_completion(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 80000,
        tools: Optional[List[Dict]] = None,
    ) -> ModelResponse:
        system_messages = [m.get("content", "") for m in messages if m.get("role") == "system"]
        anthropic_messages = [
            {"role": m["role"], "content": m.get("content", "")}
            for m in messages
            if m.get("role") in ("user", "assistant")
        ]
        payload: dict[str, Any] = {
            "model": model,
            "messages": anthropic_messages or [{"role": "user", "content": "Hello"}],
            "system": "\n".join(system_messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = [
                {
                    "name": tool["function"]["name"],
                    "description": tool["function"].get("description", ""),
                    "input_schema": tool["function"].get("parameters", {"type": "object", "properties": {}}),
                }
                for tool in tools
            ]

        logger.info(
            "Anthropic call: baseUrl=%s model=%s msgs=%d temp=%.1f maxTokens=%d apiKey=%s",
            self.base_url or "<default>",
            model,
            len(anthropic_messages),
            temperature,
            max_tokens,
            mask_api_key(self.api_key),
        )
        if self.is_full_url:
            response_payload = await self._request_full_url(payload)
            text_parts = []
            tool_calls = []
            for block in response_payload.get("content", []):
                if block.get("type") == "text":
                    text_parts.append(block.get("text", ""))
                elif block.get("type") == "tool_use":
                    tool_calls.append({
                        "id": block.get("id", ""),
                        "name": block.get("name", ""),
                        "arguments": block.get("input", {}) or {},
                    })
            usage = response_payload.get("usage", {})
            return ModelResponse(
                text="".join(text_parts),
                input_tokens=usage.get("input_tokens", 0),
                output_tokens=usage.get("output_tokens", 0),
                cost_cents=None,
                tool_calls=tool_calls or None,
            )

        response = await self.client.messages.create(**payload)

        text_parts: list[str] = []
        tool_calls = []
        for block in response.content:
            if getattr(block, "type", "") == "text":
                text_parts.append(getattr(block, "text", ""))
            elif getattr(block, "type", "") == "tool_use":
                tool_calls.append({
                    "id": getattr(block, "id", ""),
                    "name": getattr(block, "name", ""),
                    "arguments": getattr(block, "input", {}) or {},
                })

        usage = response.usage
        return ModelResponse(
            text="".join(text_parts),
            input_tokens=getattr(usage, "input_tokens", 0),
            output_tokens=getattr(usage, "output_tokens", 0),
            cost_cents=None,
            tool_calls=tool_calls or None,
        )

    async def _request_full_url(self, payload: dict[str, Any]) -> dict[str, Any]:
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=10.0)) as client:
            response = await client.post(self.base_url, json=payload, headers=headers)
            response.raise_for_status()
            return response.json()


def create_provider(provider_id: str, base_url: str, api_key: str, is_full_url: bool = False):
    """Factory: create concrete provider by provider_id."""
    if provider_id == "mock":
        from app.core.model.mock_provider import MockProvider
        logger.info("Creating MockProvider")
        return MockProvider()

    if provider_id == "anthropic":
        logger.info("Creating AnthropicProvider base_url=%s", base_url)
        return AnthropicProvider(base_url=base_url, api_key=api_key, is_full_url=is_full_url)

    logger.info("Creating OpenAICompatibleProvider base_url=%s", base_url)
    return OpenAICompatibleProvider(base_url=base_url, api_key=api_key, is_full_url=is_full_url)
