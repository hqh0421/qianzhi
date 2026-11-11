"""Bridge workspace ``ModelConfig`` records to the runtime chat-model layer.

The bridge deliberately reuses Qianzhi's provider layer.  This keeps custom
OpenAI-compatible gateways, full-URL endpoints, retry policy and secret
handling in one place instead of introducing a second provider registry.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, AsyncIterator, Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, convert_to_openai_messages
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import ConfigDict, Field, PrivateAttr, SecretStr

from app.core.model.openai_provider import create_provider
from app.core.model.provider import ModelProvider, resolve_thinking_level


class QianzhiChatModel(BaseChatModel):
    """Async chat model backed by an existing Qianzhi provider."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    provider_id: str
    model_name: str
    base_url: str = Field(repr=False)
    is_full_url: bool = False
    temperature: float = 0.7
    max_tokens: int = 12000
    thinking_mode: bool = False
    api_key: SecretStr = Field(exclude=True, repr=False)

    _provider: ModelProvider = PrivateAttr()
    _bound_tools: tuple[dict[str, Any], ...] = PrivateAttr(default=())

    def __init__(self, *, provider: ModelProvider | None = None, **data: Any) -> None:
        super().__init__(**data)
        self._provider = provider or create_provider(
            self.provider_id,
            self.base_url,
            self.api_key.get_secret_value(),
            is_full_url=self.is_full_url,
        )

    @property
    def _llm_type(self) -> str:
        return "qianzhi-provider"

    @property
    def _identifying_params(self) -> dict[str, Any]:
        return {"provider_id": self.provider_id, "model": self.model_name}

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> QianzhiChatModel:
        if kwargs.get("tool_choice") not in (None, "auto"):
            raise ValueError("Qianzhi provider bridge currently supports automatic tool choice only")
        clone = self.model_copy(deep=False)
        clone._provider = self._provider
        clone._bound_tools = tuple(convert_to_openai_tool(tool) for tool in tools)
        return clone

    @staticmethod
    def _messages(messages: list[BaseMessage]) -> list[dict[str, Any]]:
        converted = convert_to_openai_messages(messages)
        return list(converted) if isinstance(converted, list) else [converted]

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        if stop:
            raise ValueError("Qianzhi provider bridge does not yet support stop sequences")
        response = await self._provider.chat_completion(
            model=self.model_name,
            messages=self._messages(messages),
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            tools=list(self._bound_tools) or None,
            thinking_level=resolve_thinking_level(model_config=self),
        )
        tool_calls = [
            {"id": item.get("id") or "", "name": item["name"], "args": item.get("arguments") or {}}
            for item in (response.tool_calls or [])
        ]
        message = AIMessage(
            content=response.text,
            tool_calls=tool_calls,
            usage_metadata={
                "input_tokens": response.input_tokens,
                "output_tokens": response.output_tokens,
                "total_tokens": response.input_tokens + response.output_tokens,
                # LangChain 的标准嵌套字段；下游据此算缓存命中率。
                "input_token_details": {"cache_read": response.cached_input_tokens},
            },
            response_metadata={"finish_reason": response.finish_reason},
        )
        return ChatResult(generations=[ChatGeneration(message=message)])

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        raise RuntimeError("Qianzhi provider models are async-only; use ainvoke/astream")

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        if stop:
            raise ValueError("Qianzhi provider bridge does not yet support stop sequences")
        async for text in self._provider.chat_completion_stream(
            model=self.model_name,
            messages=self._messages(messages),
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            tools=list(self._bound_tools) or None,
            thinking_level=resolve_thinking_level(model_config=self),
        ):
            yield ChatGenerationChunk(message=AIMessageChunk(content=text))


def model_config_fingerprint(config: Any) -> str:
    """Return a non-secret binding digest so checkpoint reuse detects changes."""
    secret_digest = hashlib.sha256(str(getattr(config, "api_key", "")).encode()).hexdigest()
    payload = {
        "provider_id": getattr(config, "provider_id", None),
        "model": getattr(config, "model", None),
        "base_url": getattr(config, "base_url", None),
        "is_full_url": bool(getattr(config, "is_full_url", False)),
        "temperature": getattr(config, "temperature", None),
        "max_tokens": getattr(config, "max_tokens", None),
        "thinking_mode": bool(getattr(config, "thinking_mode", False)),
        "credential_digest": secret_digest,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def create_chat_model(config: Any, *, provider: ModelProvider | None = None) -> QianzhiChatModel:
    """Validate and adapt a workspace-owned LLM configuration."""
    if getattr(config, "model_type", "llm") != "llm":
        raise ValueError("Agent execution requires an llm ModelConfig")
    if not getattr(config, "enabled", True):
        raise ValueError("Disabled ModelConfig cannot be used for agent execution")
    return QianzhiChatModel(
        provider_id=config.provider_id,
        model_name=config.model,
        base_url=config.base_url,
        is_full_url=bool(getattr(config, "is_full_url", False)),
        temperature=float(getattr(config, "temperature", 0.7)),
        max_tokens=int(getattr(config, "max_tokens", 12000)),
        thinking_mode=bool(getattr(config, "thinking_mode", False)),
        api_key=SecretStr(str(getattr(config, "api_key", ""))),
        provider=provider,
    )
