from types import SimpleNamespace

import pytest

pytest.importorskip("langchain_core", reason="Install the agent runtime dependencies to run native adapter tests")

from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel

from app.core.agent.engine import InMemoryCheckpointStore
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.framework.model_adapter import create_chat_model, model_config_fingerprint
from app.core.agent.harness import create_native_agent
from app.core.model.provider import ModelResponse


class Input(BaseModel):
    query: str


class Provider:
    def __init__(self, *, text="", tool_calls=None):
        self.calls = []
        self.text = text
        self.tool_calls = (
            tool_calls
            if tool_calls is not None
            else [
                {"id": "call-1", "name": "search", "arguments": {"query": "q"}},
            ]
        )

    async def chat_completion(self, **kwargs):
        self.calls.append(kwargs)
        return ModelResponse(
            text=self.text,
            input_tokens=7,
            output_tokens=3,
            finish_reason="tool_calls",
            tool_calls=self.tool_calls,
        )

    async def chat_completion_stream(self, **kwargs):
        self.calls.append(kwargs)
        for value in ("a", "b"):
            yield value


def config(**overrides):
    values = {
        "provider_id": "custom",
        "model_type": "llm",
        "model": "model-1",
        "base_url": "https://models.example/v1",
        "is_full_url": False,
        "api_key": "top-secret",
        "temperature": 0.2,
        "max_tokens": 321,
        "thinking_mode": True,
        "enabled": True,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


@pytest.mark.asyncio
async def test_model_config_drives_messages_tools_parameters_and_usage():
    provider = Provider()
    model = create_chat_model(config(), provider=provider).bind_tools(
        [
            {
                "name": "search",
                "description": "Search",
                "parameters": Input.model_json_schema(),
            }
        ]
    )

    result = await model.ainvoke([HumanMessage(content="hello")])

    assert isinstance(result, AIMessage)
    assert result.tool_calls == [{"id": "call-1", "name": "search", "args": {"query": "q"}, "type": "tool_call"}]
    assert result.usage_metadata == {
        "input_tokens": 7,
        "output_tokens": 3,
        "total_tokens": 10,
        "input_token_details": {"cache_read": 0},
    }
    call = provider.calls[0]
    assert call["model"] == "model-1" and call["temperature"] == 0.2 and call["max_tokens"] == 321
    assert call["thinking_level"] == "medium"
    assert call["messages"] == [{"role": "user", "content": "hello"}]
    assert call["tools"][0]["function"]["name"] == "search"


@pytest.mark.asyncio
async def test_streaming_uses_provider_without_exposing_credentials():
    provider = Provider()
    model = create_chat_model(config(), provider=provider)
    chunks = [chunk async for chunk in model.astream("hello")]
    assert "".join(chunk.content for chunk in chunks) == "ab"
    assert "top-secret" not in repr(model) and "top-secret" not in str(model.model_dump())


def test_config_validation_and_fingerprint_cover_runtime_changes():
    with pytest.raises(ValueError, match="llm"):
        create_chat_model(config(model_type="text-embedding"), provider=Provider())
    with pytest.raises(ValueError, match="Disabled"):
        create_chat_model(config(enabled=False), provider=Provider())
    assert model_config_fingerprint(config()) != model_config_fingerprint(config(model="model-2"))
    assert model_config_fingerprint(config()) != model_config_fingerprint(config(api_key="rotated"))


@pytest.mark.asyncio
async def test_model_config_runs_through_native_agent_harness():
    provider = Provider(text="platform model succeeded", tool_calls=[])
    agent = create_native_agent(
        AgentDefinition(name="configured-model"),
        model_config=config(),
        model_provider=provider,
        tools=[],
        checkpointer=InMemoryCheckpointStore(),
        revision="test-v1",
    )

    result = await agent.run(
        [{"role": "user", "content": "hello"}],
        context=AgentExecutionContext(
            workspace_id="workspace",
            conversation_id="conversation",
            actor_user_id="user",
        ),
    )

    assert result.status == "succeeded"
    assert result.content == "platform model succeeded"
    assert provider.calls[0]["model"] == "model-1"
