"""LLM providers built on official OpenAI / Anthropic SDKs."""

from __future__ import annotations

import asyncio
import json
import random
import time
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx
from anthropic import AsyncAnthropic
from openai import AsyncOpenAI

from app.config import settings
from app.core.model.auth import mask_api_key, normalize_api_key
from app.core.model.provider import ModelResponse
from app.libs.logging import get_logger, safe_log_preview

logger = get_logger("model.openai")

RETRYABLE_STATUS_CODES = {408, 409, 429, 500, 502, 503, 504}


def _build_timeout() -> httpx.Timeout:
    return httpx.Timeout(
        connect=settings.model_http_connect_timeout,
        read=settings.model_http_read_timeout,
        write=settings.model_http_write_timeout,
        pool=settings.model_http_pool_timeout,
    )


def _build_http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=_build_timeout(),
        trust_env=settings.model_http_trust_env,
    )


def _parse_retry_after_ms(value: str | None) -> int | None:
    if not value:
        return None
    try:
        seconds = int(value.strip())
    except (TypeError, ValueError):
        return None
    if seconds <= 0:
        return None
    return seconds * 1000


def _retry_delay_ms(attempt: int, retry_after_ms: int | None) -> int:
    if retry_after_ms and retry_after_ms > 0:
        return retry_after_ms
    base = max(100, settings.model_http_retry_base_delay_ms)
    capped = min(
        settings.model_http_retry_max_delay_ms,
        int(base * (2 ** max(0, attempt - 1))),
    )
    return capped + random.randint(0, base)


def _is_retryable_error(error: Exception) -> tuple[bool, str, int | None]:
    if isinstance(error, (httpx.TimeoutException, httpx.NetworkError)):
        return True, error.__class__.__name__, None

    status_code = getattr(error, "status_code", None)
    response = getattr(error, "response", None)
    if status_code is None and response is not None:
        status_code = getattr(response, "status_code", None)
    if status_code in RETRYABLE_STATUS_CODES:
        retry_after = None
        headers = getattr(response, "headers", None)
        if headers is not None:
            retry_after = _parse_retry_after_ms(headers.get("retry-after"))
        return True, f"status_{status_code}", retry_after

    message = str(error).lower()
    if any(keyword in message for keyword in ("timeout", "temporarily unavailable", "connection reset")):
        return True, "message_match", None
    return False, "", None


def _format_upstream_error(error: Exception, *, base_url: str, model: str, attempts: int) -> str:
    if isinstance(error, httpx.ReadTimeout):
        return (
            f"模型服务读取超时：{model} 在 {settings.model_http_read_timeout}s 内没有返回完整响应；"
            f"已尝试 {attempts} 次。请检查上游模型服务、网络代理或调大 MODEL_HTTP_READ_TIMEOUT。"
        )
    if isinstance(error, httpx.TimeoutException):
        return (
            f"模型服务请求超时：{model}，已尝试 {attempts} 次。"
            f"当前 timeout=(connect:{settings.model_http_connect_timeout}s, "
            f"read:{settings.model_http_read_timeout}s, write:{settings.model_http_write_timeout}s)。"
        )
    status_code = getattr(error, "status_code", None)
    response = getattr(error, "response", None)
    if status_code is None and response is not None:
        status_code = getattr(response, "status_code", None)
    if status_code:
        return f"模型服务返回 HTTP {status_code}：{model}，baseUrl={base_url}。{str(error)[:300]}"
    return f"模型调用失败：{model}，baseUrl={base_url}。{str(error)[:300]}"


def _extract_cached_tokens(usage: Any) -> int:
    """读取本次调用命中前缀缓存的输入 token 数。

    三家字段名不同，按优先级尝试：OpenAI 兼容网关的
    `prompt_tokens_details.cached_tokens`、DeepSeek 的 `prompt_cache_hit_tokens`、
    Anthropic 的 `cache_read_input_tokens`。usage 可能是 SDK 对象也可能是 dict
    （全 URL 网关走 dict），两种都兼容。读不到返回 0。

    没有这个数字就没法判断优化是否生效——缓存命中率是 agent 成本的第一指标，
    而且命中率长期为 0 往往意味着前缀被某个动态值污染，属于必须能看见的故障。
    """

    def _get(obj: Any, key: str) -> Any:
        if obj is None:
            return None
        if isinstance(obj, dict):
            return obj.get(key)
        return getattr(obj, key, None)

    details = _get(usage, "prompt_tokens_details")
    for raw in (
        _get(details, "cached_tokens") if details is not None else None,
        _get(usage, "prompt_cache_hit_tokens"),
        _get(usage, "cache_read_input_tokens"),
    ):
        if raw is None:
            continue
        try:
            return max(0, int(raw))
        except (TypeError, ValueError):
            continue
    return 0


class OpenAICompatibleProvider:
    """OpenAI SDK provider for OpenAI-compatible APIs."""

    def __init__(self, base_url: str, api_key: str, is_full_url: bool = False, provider_id: str = ""):
        self.base_url = base_url.rstrip("/")
        self.is_full_url = is_full_url
        self.provider_id = provider_id
        self.api_key = normalize_api_key(api_key)
        self.http_client = _build_http_client()
        kwargs: dict[str, Any] = {
            "api_key": self.api_key,
            "timeout": _build_timeout(),
            "max_retries": 0,
            "http_client": self.http_client,
        }
        if self.base_url and not self.is_full_url:
            kwargs["base_url"] = self.base_url
        self.client = AsyncOpenAI(**kwargs)

    def _resolve_openai_reasoning_effort(self, thinking_level: str | None) -> str | None:
        """将 thinking_level 映射为 OpenAI 官方的 reasoning_effort。

        仅对 OpenAI / Azure OpenAI 生效；其他 OpenAI 兼容网关不发送该参数。
        """
        if self.provider_id not in ("openai", "azure-openai"):
            return None
        if not thinking_level:
            return None
        mapping = {
            "minimal": "low",
            "low": "low",
            "medium": "medium",
            "high": "high",
            "max": "high",
        }
        return mapping.get(thinking_level, "medium")

    def _extract_text_content(self, value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, str):
            return value
        if isinstance(value, list):
            return "".join(self._extract_text_content(item) for item in value)
        if isinstance(value, dict):
            for key in ("text", "content", "output_text", "reasoning_content", "reasoning", "answer"):
                text = self._extract_text_content(value.get(key))
                if text:
                    return text
            return ""
        for attr in ("text", "content", "output_text", "reasoning_content", "reasoning", "answer"):
            if hasattr(value, attr):
                text = self._extract_text_content(getattr(value, attr))
                if text:
                    return text
        return ""

    def _raw_to_dict(self, raw: Any) -> dict[str, Any]:
        if isinstance(raw, dict):
            return raw
        if hasattr(raw, "model_dump"):
            try:
                dumped = raw.model_dump()
                if isinstance(dumped, dict):
                    return dumped
            except Exception:
                return {}
        return {}

    def _ollama_native_chat_url(self) -> str:
        base_url = self.base_url
        if base_url.endswith("/v1"):
            base_url = base_url[:-3]
        return f"{base_url.rstrip('/')}/api/chat"

    async def _ollama_chat_completion(
        self,
        *,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float,
        max_tokens: int,
        tools: Optional[List[Dict]],
        response_format: Optional[Dict[str, Any]],
        thinking_level: Optional[str],
    ) -> ModelResponse:
        """Use Ollama's native API so local reasoning models can disable thinking."""
        ollama_messages: list[dict[str, Any]] = []
        for message in messages:
            content = message.get("content", "")
            if not isinstance(content, list):
                ollama_messages.append(dict(message))
                continue
            text_parts: list[str] = []
            images: list[str] = []
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "text":
                    text_parts.append(str(part.get("text") or ""))
                elif part.get("type") == "image_url":
                    url = str((part.get("image_url") or {}).get("url") or "")
                    if url.startswith("data:image/") and "," in url:
                        images.append(url.split(",", 1)[1])
            converted = {"role": message.get("role", "user"), "content": "\n".join(text_parts)}
            if images:
                converted["images"] = images
            ollama_messages.append(converted)

        payload: dict[str, Any] = {
            "model": model,
            "messages": ollama_messages,
            "stream": False,
            "think": bool(thinking_level),
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }
        if response_format and response_format.get("type") == "json_object":
            payload["format"] = "json"
        if tools:
            payload["tools"] = tools

        started_at = time.perf_counter()
        response = await self.http_client.post(
            self._ollama_native_chat_url(),
            json=payload,
            headers={"Authorization": f"Bearer {self.api_key}"},
        )
        response.raise_for_status()
        raw = response.json()
        message = raw.get("message") if isinstance(raw, dict) else {}
        message = message if isinstance(message, dict) else {}
        content = self._extract_text_content(message.get("content"))
        if thinking_level and not content:
            content = self._extract_text_content(message.get("thinking"))
        tool_calls = self._extract_openai_tool_calls(message.get("tool_calls"))
        input_tokens = int(raw.get("prompt_eval_count") or 0)
        output_tokens = int(raw.get("eval_count") or 0)
        finish_reason = str(raw.get("done_reason") or "stop")
        duration_ms = int((time.perf_counter() - started_at) * 1000)
        logger.info(
            "Ollama native call done: model=%s inputTokens=%d outputTokens=%d "
            "toolCalls=%d finishReason=%s durationMs=%d",
            model,
            input_tokens,
            output_tokens,
            len(tool_calls or []),
            finish_reason,
            duration_ms,
        )
        return ModelResponse(
            text=content,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_cents=0,
            tool_calls=tool_calls,
            finish_reason=finish_reason,
        )

    async def chat_completion(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 12000,
        tools: Optional[List[Dict]] = None,
        response_format: Optional[Dict[str, Any]] = None,
        reasoning_effort: Optional[str] = None,
        verbosity: Optional[str] = None,
        thinking_level: Optional[str] = None,
        previous_interaction_id: Optional[str] = None,
    ) -> ModelResponse:
        if self.provider_id == "ollama" and not self.is_full_url:
            return await self._ollama_chat_completion(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                tools=tools,
                response_format=response_format,
                thinking_level=thinking_level,
            )
        # Anthropic 使用独立的 AnthropicProvider；本 provider 面向 OpenAI 协议。
        # OpenAI 官方 / Azure OpenAI 的 reasoning 模型使用 reasoning_effort；
        # 其他 OpenAI 兼容网关通常不认识 thinking 字段，直接忽略可避免 400。
        openai_reasoning_effort = reasoning_effort or self._resolve_openai_reasoning_effort(thinking_level)
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_completion_tokens": max_tokens,
            "stream": False,
        }
        advanced_fields = {
            "response_format": response_format,
            "reasoning_effort": openai_reasoning_effort,
            "verbosity": verbosity,
            "previous_response_id": previous_interaction_id,
        }
        payload.update({key: value for key, value in advanced_fields.items() if value is not None})
        if tools:
            payload["tools"] = tools
            # Agent loops must be allowed to either call a tool or answer the
            # user directly.  Keeping this consistent with the streaming path
            # also prevents a network fallback from changing model semantics.
            payload["tool_choice"] = "auto"

        logger.info(
            "OpenAI-compatible call: baseUrl=%s model=%s msgs=%d temp=%.1f maxTokens=%d apiKey=%s timeout=(connect:%s read:%s write:%s pool:%s) trustEnv=%s",
            self.base_url,
            model,
            len(messages),
            temperature,
            max_tokens,
            mask_api_key(self.api_key),
            settings.model_http_connect_timeout,
            settings.model_http_read_timeout,
            settings.model_http_write_timeout,
            settings.model_http_pool_timeout,
            settings.model_http_trust_env,
        )
        started_at = time.perf_counter()

        async def _do_request() -> tuple[Any, str]:
            if self.is_full_url:
                resp = await self._request_full_url(payload)
                return resp, "full_url"
            resp = await self.client.chat.completions.create(**payload)
            return resp, "sdk"

        async def _parse_response(raw: Any, source: str) -> tuple[str, dict, str, list | None, int, int]:
            if source == "full_url":
                choice = raw.get("choices", [{}])[0]
                message = choice.get("message", {})
                finish_reason = choice.get("finish_reason")
                content = (
                    self._extract_text_content(message.get("content"))
                    or self._extract_text_content(message.get("reasoning_content"))
                    or self._extract_text_content(choice.get("text"))
                    or self._extract_text_content(raw.get("output_text"))
                    or self._extract_text_content(raw.get("output"))
                )
                usage = raw.get("usage", {})
                input_tokens = usage.get("prompt_tokens", 0)
                output_tokens = usage.get("completion_tokens", 0)
                tool_calls = self._extract_openai_tool_calls(message.get("tool_calls"))
                return content, usage, finish_reason, tool_calls, input_tokens, output_tokens

            choice = raw.choices[0] if raw.choices else None
            message = choice.message if choice else None
            finish_reason = getattr(choice, "finish_reason", None) if choice else None
            raw_dict = self._raw_to_dict(raw)
            choice_dict = (raw_dict.get("choices") or [{}])[0] if isinstance(raw_dict.get("choices"), list) else {}
            message_dict = choice_dict.get("message", {}) if isinstance(choice_dict, dict) else {}
            content = (
                self._extract_text_content(getattr(message, "content", None) if message else None)
                or self._extract_text_content(getattr(message, "reasoning_content", None) if message else None)
                or self._extract_text_content(message_dict.get("content"))
                or self._extract_text_content(message_dict.get("reasoning_content"))
                or self._extract_text_content(choice_dict.get("text") if isinstance(choice_dict, dict) else None)
                or self._extract_text_content(raw_dict.get("output_text"))
                or self._extract_text_content(raw_dict.get("output"))
            )
            usage = raw.usage
            input_tokens = usage.prompt_tokens if usage else 0
            output_tokens = usage.completion_tokens if usage else 0
            tool_calls = None
            if message and message.tool_calls:
                tool_calls = []
                for tc in message.tool_calls:
                    args_str = tc.function.arguments or "{}"
                    try:
                        args = json.loads(args_str)
                    except Exception as exc:
                        logger.warning(
                            "OpenAI-compatible tool arguments invalid JSON: model=%s tool=%s argChars=%d args=%s error=%s",
                            model,
                            tc.function.name,
                            len(args_str),
                            safe_log_preview(args_str, 1000),
                            str(exc),
                        )
                        args = {}
                    tool_calls.append({
                        "id": tc.id,
                        "name": tc.function.name,
                        "arguments": args,
                    })
            return content, usage, finish_reason, tool_calls, input_tokens, output_tokens

        attempt = 0
        max_attempts = max(1, settings.model_http_max_retries + 1)
        stripped_advanced_fields = False
        retried_empty_with_max_tokens = False
        cached_input_tokens = 0
        while True:
            try:
                raw, source = await _do_request()
                (
                    content,
                    usage,
                    finish_reason,
                    tool_calls,
                    input_tokens,
                    output_tokens,
                ) = await _parse_response(raw, source)
                cached_input_tokens = _extract_cached_tokens(usage)
                if (
                    not content.strip()
                    and not tool_calls
                    and "max_completion_tokens" in payload
                    and not retried_empty_with_max_tokens
                ):
                    retried_empty_with_max_tokens = True
                    payload["max_tokens"] = payload.pop("max_completion_tokens")
                    logger.warning(
                        "OpenAI-compatible call returned empty text, retrying with max_tokens: baseUrl=%s model=%s finishReason=%s",
                        self.base_url,
                        model,
                        finish_reason or "",
                    )
                    continue
                break
            except Exception as exc:
                err_str = str(exc).lower()
                if not stripped_advanced_fields and any(
                    keyword in err_str
                    for keyword in (
                        "response_format",
                        "reasoning_effort",
                        "verbosity",
                        "thinking",
                        "previous_response_id",
                        "max_completion_tokens",
                        "unknown parameter",
                        "extra fields not permitted",
                        "unexpected keyword",
                    )
                ):
                    stripped_advanced_fields = True
                    for field_name in ("response_format", "reasoning_effort", "verbosity", "thinking", "previous_response_id"):
                        payload.pop(field_name, None)
                    if "max_completion_tokens" in payload:
                        payload["max_tokens"] = payload.pop("max_completion_tokens")
                    logger.warning(
                        "OpenAI-compatible call advanced fields unsupported by %s/%s, retrying without them: %s",
                        self.base_url,
                        model,
                        str(exc)[:300],
                    )
                    continue
                retryable, retry_reason, retry_after_ms = _is_retryable_error(exc)
                if not retryable or attempt + 1 >= max_attempts:
                    raise RuntimeError(
                        _format_upstream_error(exc, base_url=self.base_url, model=model, attempts=attempt + 1)
                    ) from exc
                attempt += 1
                delay_ms = _retry_delay_ms(attempt, retry_after_ms)
                logger.warning(
                    "OpenAI-compatible call retry: baseUrl=%s model=%s attempt=%d/%d reason=%s delayMs=%d error=%s",
                    self.base_url,
                    model,
                    attempt,
                    max_attempts - 1,
                    retry_reason,
                    delay_ms,
                    str(exc)[:300],
                )
                await asyncio.sleep(delay_ms / 1000)

        duration_ms = int((time.perf_counter() - started_at) * 1000)
        logger.info(
            "OpenAI-compatible call done: model=%s inputTokens=%d outputTokens=%d toolCalls=%d finishReason=%s durationMs=%d",
            model,
            input_tokens,
            output_tokens,
            len(tool_calls or []),
            finish_reason or "",
            duration_ms,
        )

        return ModelResponse(
            text=content,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_cents=None,
            tool_calls=tool_calls,
            finish_reason=finish_reason,
            cached_input_tokens=cached_input_tokens,
        )

    async def _request_full_url(self, payload: dict[str, Any]) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        async with _build_http_client() as client:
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
            except Exception as exc:
                logger.warning(
                    "OpenAI-compatible full-url tool arguments invalid JSON: tool=%s argChars=%d args=%s error=%s",
                    fn.get("name", ""),
                    len(args_str),
                    safe_log_preview(args_str, 1000),
                    str(exc),
                )
                args = {}
            tool_calls.append({
                "id": tc.get("id", ""),
                "name": fn.get("name", ""),
                "arguments": args,
            })
        return tool_calls

    async def chat_completion_stream(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 12000,
        tools: Optional[List[Dict]] = None,
        response_format: Optional[Dict[str, Any]] = None,
        reasoning_effort: Optional[str] = None,
        verbosity: Optional[str] = None,
        thinking_level: Optional[str] = None,
        previous_interaction_id: Optional[str] = None,
    ) -> AsyncIterator[str]:
        """流式调用模型，逐 token yield 文本片段。"""
        openai_reasoning_effort = reasoning_effort or self._resolve_openai_reasoning_effort(thinking_level)
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_completion_tokens": max_tokens,
            "stream": True,
        }
        advanced_fields = {
            "response_format": response_format,
            "reasoning_effort": openai_reasoning_effort,
            "verbosity": verbosity,
            "previous_response_id": previous_interaction_id,
        }
        payload.update({key: value for key, value in advanced_fields.items() if value is not None})
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        if self.is_full_url:
            async for chunk in self._stream_full_url(payload):
                yield chunk
            return

        try:
            stream = await self.client.chat.completions.create(**payload)
            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                content = (
                    self._extract_text_content(getattr(delta, "content", None))
                    or self._extract_text_content(getattr(delta, "reasoning_content", None))
                    or self._extract_text_content(getattr(delta, "text", None))
                )
                if content:
                    yield content
        except Exception as exc:
            if "max_completion_tokens" in payload and any(
                keyword in str(exc).lower()
                for keyword in ("max_completion_tokens", "unknown parameter", "extra fields not permitted", "unexpected keyword")
            ):
                payload["max_tokens"] = payload.pop("max_completion_tokens")
                logger.warning(
                    "OpenAI stream max_completion_tokens unsupported, retrying with max_tokens: model=%s error=%s",
                    model,
                    str(exc)[:300],
                )
                stream = await self.client.chat.completions.create(**payload)
                async for chunk in stream:
                    if not chunk.choices:
                        continue
                    delta = chunk.choices[0].delta
                    content = (
                        self._extract_text_content(getattr(delta, "content", None))
                        or self._extract_text_content(getattr(delta, "reasoning_content", None))
                        or self._extract_text_content(getattr(delta, "text", None))
                    )
                    if content:
                        yield content
                return
            logger.warning("OpenAI stream error: model=%s error=%s", model, str(exc)[:300])
            raise

    async def _stream_full_url(self, payload: dict[str, Any]) -> AsyncIterator[str]:
        """full_url 模式的流式请求。"""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        async with _build_http_client() as client:
            async with client.stream("POST", self.base_url, json=payload, headers=headers) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    raw = line[6:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    try:
                        obj = json.loads(raw)
                        delta = obj.get("choices", [{}])[0].get("delta", {})
                        content = (
                            self._extract_text_content(delta.get("content"))
                            or self._extract_text_content(delta.get("reasoning_content"))
                            or self._extract_text_content(delta.get("text"))
                        )
                        if content:
                            yield content
                    except (json.JSONDecodeError, IndexError, KeyError):
                        continue


class AnthropicProvider:
    """Anthropic official SDK provider."""

    def __init__(self, base_url: str, api_key: str, is_full_url: bool = False):
        self.base_url = base_url.rstrip("/")
        self.is_full_url = is_full_url
        self.api_key = normalize_api_key(api_key)
        self.http_client = _build_http_client()
        kwargs: dict[str, Any] = {
            "api_key": self.api_key,
            "timeout": _build_timeout(),
            "max_retries": 0,
            "http_client": self.http_client,
        }
        if self.base_url and not self.is_full_url:
            kwargs["base_url"] = self.base_url
        self.client = AsyncAnthropic(**kwargs)

    async def chat_completion(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 12000,
        tools: Optional[List[Dict]] = None,
        response_format: Optional[Dict[str, Any]] = None,
        reasoning_effort: Optional[str] = None,
        verbosity: Optional[str] = None,
        thinking_level: Optional[str] = None,
        previous_interaction_id: Optional[str] = None,
    ) -> ModelResponse:
        system_messages = [m.get("content", "") for m in messages if m.get("role") == "system"]
        anthropic_messages = []
        for message in messages:
            if message.get("role") not in ("user", "assistant"):
                continue
            content = message.get("content", "")
            if isinstance(content, list):
                blocks: list[dict[str, Any]] = []
                for part in content:
                    if not isinstance(part, dict):
                        continue
                    if part.get("type") == "text":
                        blocks.append({"type": "text", "text": str(part.get("text") or "")})
                    elif part.get("type") == "image_url":
                        url = str((part.get("image_url") or {}).get("url") or "")
                        if url.startswith("data:image/") and "," in url:
                            header, data = url.split(",", 1)
                            media_type = header[5:].split(";", 1)[0]
                            blocks.append({
                                "type": "image",
                                "source": {"type": "base64", "media_type": media_type, "data": data},
                            })
                content = blocks
            anthropic_messages.append({"role": message["role"], "content": content})
        payload: dict[str, Any] = {
            "model": model,
            "messages": anthropic_messages or [{"role": "user", "content": "Hello"}],
            "system": "\n".join(system_messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if thinking_level:
            payload["thinking"] = {"type": "enabled", "budget_tokens": max(1024, min(max_tokens // 2, 8192))}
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
            "Anthropic call: baseUrl=%s model=%s msgs=%d temp=%.1f maxTokens=%d apiKey=%s timeout=(connect:%s read:%s write:%s pool:%s) trustEnv=%s",
            self.base_url or "<default>",
            model,
            len(anthropic_messages),
            temperature,
            max_tokens,
            mask_api_key(self.api_key),
            settings.model_http_connect_timeout,
            settings.model_http_read_timeout,
            settings.model_http_write_timeout,
            settings.model_http_pool_timeout,
            settings.model_http_trust_env,
        )
        started_at = time.perf_counter()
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
            finish_reason = response_payload.get("stop_reason")
            duration_ms = int((time.perf_counter() - started_at) * 1000)
            logger.info(
                "Anthropic call done: model=%s inputTokens=%d outputTokens=%d toolCalls=%d finishReason=%s durationMs=%d",
                model,
                usage.get("input_tokens", 0),
                usage.get("output_tokens", 0),
                len(tool_calls),
                finish_reason or "",
                duration_ms,
            )
            return ModelResponse(
                text="".join(text_parts),
                input_tokens=usage.get("input_tokens", 0),
                output_tokens=usage.get("output_tokens", 0),
                cost_cents=None,
                tool_calls=tool_calls or None,
                finish_reason=finish_reason,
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
        finish_reason = getattr(response, "stop_reason", None)
        duration_ms = int((time.perf_counter() - started_at) * 1000)
        logger.info(
            "Anthropic call done: model=%s inputTokens=%d outputTokens=%d toolCalls=%d finishReason=%s durationMs=%d",
            model,
            getattr(usage, "input_tokens", 0),
            getattr(usage, "output_tokens", 0),
            len(tool_calls),
            finish_reason or "",
            duration_ms,
        )
        return ModelResponse(
            text="".join(text_parts),
            input_tokens=getattr(usage, "input_tokens", 0),
            output_tokens=getattr(usage, "output_tokens", 0),
            cost_cents=None,
            tool_calls=tool_calls or None,
            finish_reason=finish_reason,
        )

    async def _request_full_url(self, payload: dict[str, Any]) -> dict[str, Any]:
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        async with _build_http_client() as client:
            response = await client.post(self.base_url, json=payload, headers=headers)
            response.raise_for_status()
            return response.json()

    async def chat_completion_stream(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 12000,
        tools: Optional[List[Dict]] = None,
        response_format: Optional[Dict[str, Any]] = None,
        reasoning_effort: Optional[str] = None,
        verbosity: Optional[str] = None,
        thinking_level: Optional[str] = None,
        previous_interaction_id: Optional[str] = None,
    ) -> AsyncIterator[str]:
        """流式调用 Anthropic 模型，逐 token yield 文本片段。"""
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
        if thinking_level:
            payload["thinking"] = {"type": "enabled", "budget_tokens": max(1024, min(max_tokens // 2, 8192))}
        if tools:
            payload["tools"] = [
                {
                    "name": tool["function"]["name"],
                    "description": tool["function"].get("description", ""),
                    "input_schema": tool["function"].get("parameters", {"type": "object", "properties": {}}),
                }
                for tool in tools
            ]

        if self.is_full_url:
            async for chunk in self._stream_full_url_anthropic(payload):
                yield chunk
            return

        try:
            async with self.client.messages.stream(**payload) as stream:
                async for text in stream.text_stream:
                    yield text
        except Exception as exc:
            logger.warning("Anthropic stream error: model=%s error=%s", model, str(exc)[:300])
            raise

    async def _stream_full_url_anthropic(self, payload: dict[str, Any]) -> AsyncIterator[str]:
        """full_url 模式的 Anthropic 流式请求。"""
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload["stream"] = True
        async with _build_http_client() as client:
            async with client.stream("POST", self.base_url, json=payload, headers=headers) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    raw = line[6:].strip()
                    if not raw:
                        continue
                    try:
                        obj = json.loads(raw)
                        if obj.get("type") == "content_block_delta":
                            delta = obj.get("delta", {})
                            text = delta.get("text", "")
                            if text:
                                yield text
                    except (json.JSONDecodeError, KeyError):
                        continue


def create_provider(provider_id: str, base_url: str, api_key: str, is_full_url: bool = False):
    """Factory: create concrete provider by provider_id."""
    if provider_id == "mock":
        from app.core.model.mock_provider import MockProvider
        logger.info("Creating MockProvider")
        return MockProvider()

    if provider_id == "anthropic":
        logger.info("Creating AnthropicProvider base_url=%s", base_url)
        return AnthropicProvider(base_url=base_url, api_key=api_key, is_full_url=is_full_url)

    logger.info("Creating OpenAICompatibleProvider provider_id=%s base_url=%s", provider_id, base_url)
    return OpenAICompatibleProvider(base_url=base_url, api_key=api_key, is_full_url=is_full_url, provider_id=provider_id)

# 19/FR-6：流式结构化事件方法挂载（定义见 provider_events.py）。放本模块尾部
# 保证任何 create_provider 使用者都完成挂载——曾放在 provider_events.py 但生产
# 链路无人 import 该模块，类从未挂载，适配层 astream 全部降级 ainvoke（假流式
# 切片回放，2026-11-18 真实 key 验收暴露）。
from app.core.model.provider_events import chat_completion_stream_events  # noqa: E402

OpenAICompatibleProvider.chat_completion_stream_events = chat_completion_stream_events
