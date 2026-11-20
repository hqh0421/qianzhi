"""Bridge workspace ``ModelConfig`` records to the self-owned chat-model protocol.

The bridge deliberately reuses Qianzhi's provider layer.  This keeps custom
OpenAI-compatible gateways, full-URL endpoints, retry policy and secret
handling in one place instead of introducing a second provider registry.

Phase 1b 之后这层不再继承上游 ``BaseChatModel``：直接实现内核协议
``engine.model.ChatModelBase``——``bind_tools`` 克隆自身并固化为 OpenAI 工具
schema（字节由 ``engine/wire.py`` 决定），``ainvoke`` 走 provider 层并产出
自有 ``AIMessage``（usage 元数据形状与 wire 契约一致）。
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Sequence

from app.core.agent.engine import AIMessage, BaseMessage, ChatModelBase, to_openai_messages, to_openai_tool
from app.core.model.openai_provider import create_provider
from app.core.model.provider import ModelProvider


class QianzhiChatModel(ChatModelBase):
    """Async chat model backed by an existing Qianzhi provider."""

    def __init__(
        self,
        *,
        provider_id: str,
        model_name: str,
        base_url: str,
        api_key: str,
        is_full_url: bool = False,
        temperature: float = 0.7,
        max_tokens: int = 12000,
        thinking_mode: bool = False,
        provider: ModelProvider | None = None,
        bound_tools: tuple[dict[str, Any], ...] = (),
    ) -> None:
        self.provider_id = provider_id
        self.model_name = model_name
        self.base_url = base_url
        self.is_full_url = is_full_url
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.thinking_mode = thinking_mode
        self._api_key = api_key
        self._provider = provider or create_provider(
            self.provider_id,
            self.base_url,
            self._api_key,
            is_full_url=self.is_full_url,
        )
        self._bound_tools = bound_tools

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "QianzhiChatModel":
        if kwargs.get("tool_choice") not in (None, "auto"):
            raise ValueError("Qianzhi provider bridge currently supports automatic tool choice only")
        clone = QianzhiChatModel(
            provider_id=self.provider_id,
            model_name=self.model_name,
            base_url=self.base_url,
            api_key=self._api_key,
            is_full_url=self.is_full_url,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            thinking_mode=self.thinking_mode,
            provider=self._provider,
            bound_tools=tuple(to_openai_tool(tool) for tool in tools),
        )
        return clone

    async def ainvoke(self, messages: list[BaseMessage]) -> AIMessage:
        response = await self._provider.chat_completion(
            model=self.model_name,
            messages=to_openai_messages(messages),
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            tools=list(self._bound_tools) or None,
            thinking_level="medium" if self.thinking_mode else None,
        )
        tool_calls = [
            {"id": item.get("id") or "", "name": item["name"], "args": item.get("arguments") or {}}
            for item in (response.tool_calls or [])
        ]
        return AIMessage(
            content=response.text,
            id=response.id if hasattr(response, "id") else None,
            tool_calls=tool_calls,
            usage_metadata={
                "input_tokens": response.input_tokens,
                "output_tokens": response.output_tokens,
                "total_tokens": response.input_tokens + response.output_tokens,
                # wire 契约的标准嵌套字段；下游据此算缓存命中率。
                "input_token_details": {"cache_read": response.cached_input_tokens},
            },
            response_metadata={"finish_reason": response.finish_reason},
        )

    async def astream(self, messages: list[BaseMessage]) -> AIMessage:
        """流式调用（19/FR-6 全轮形态）：文本片段经 stream sink 透传，聚合为完整 AIMessage。

        消费 ``provider.chat_completion_stream_events``（文本 delta + tool_calls
        分片聚合 + finish）——全轮可用（含工具轮，此前因 provider 丢 tool_calls
        delta 只允许无工具轮）。流式轮 usage 以 finish 事件回传为准（provider
        未回传则缺失，sum_usage 忽略 None 口径安全）。full_url / Anthropic 形态
        provider 无 events 方法 → 降级 ainvoke（非流式）。
        """
        from app.core.agent.engine.streaming import emit_delta, emit_reasoning_delta

        events_iter = getattr(self._provider, "chat_completion_stream_events", None)
        if not callable(events_iter):
            return await self.ainvoke(messages)

        parts: list[str] = []
        tool_calls: list[dict] = []
        finish_reason = "stop"
        usage = None
        async for event in events_iter(
            model=self.model_name,
            messages=to_openai_messages(messages),
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            tools=list(self._bound_tools) or None,
            thinking_level="medium" if self.thinking_mode else None,
        ):
            if event["type"] == "text_delta":
                parts.append(event["text"])
                await emit_delta(event["text"])
            elif event["type"] == "reasoning_delta":
                # 模型思考走独立通道进思考区；绝不并入 content 聚合，
                # 否则推理原话会污染正文与落库消息。
                await emit_reasoning_delta(event["text"])
            elif event["type"] == "finish":
                finish_reason = event.get("finish_reason") or finish_reason
                usage = event.get("usage")
                for item in event.get("tool_calls") or []:
                    try:
                        args = json.loads(item.get("arguments") or "{}")
                    except (TypeError, ValueError):
                        args = {}
                    tool_calls.append({"id": item.get("id") or "", "name": item.get("name") or "", "args": args})
        usage_metadata = None
        if usage and usage.get("input_tokens") is not None:
            input_tokens = int(usage["input_tokens"] or 0)
            output_tokens = int(usage.get("output_tokens") or 0)
            usage_metadata = {
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": input_tokens + output_tokens,
                "input_token_details": {"cache_read": 0},
            }
        return AIMessage(
            content="".join(parts),
            tool_calls=tool_calls,
            usage_metadata=usage_metadata,
            response_metadata={"finish_reason": finish_reason, "streamed": True},
        )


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
        api_key=str(getattr(config, "api_key", "")),
        provider=provider,
    )
