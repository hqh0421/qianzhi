from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from app.core.agent.engine import AIMessage, HumanMessage, InMemoryCheckpointStore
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
    # 自研消息契约：tool_calls 只有 id/name/args 三键（上游 pydantic 消息会多一个 type）。
    assert result.tool_calls == [{"id": "call-1", "name": "search", "args": {"query": "q"}}]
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
async def test_model_surface_is_minimal_and_config_not_leaked():
    """Phase 1b 收口后适配器只暴露最小契约，密钥不得进 repr。

    旧形态借上游 ``BaseChatModel.astream`` 测流式不泄密；适配器不再继承上游后，
    流式面收回 runtime 层（``runtime._call_model_streaming`` 吃 provider 的
    ``chat_completion_stream``，由 harness 侧测试覆盖）。这里锁住两件事：
    适配器没有 astream 这类上游残留面、``api_key`` 不出现在对象字符串里。
    """
    provider = Provider()
    model = create_chat_model(config(), provider=provider)
    assert not hasattr(model, "astream")
    # 契约面是 repr/str：适配器实例内部为调 provider 而持有密钥属性是既定实现，
    # 但对象的字符串化不得带出凭据。
    assert "top-secret" not in repr(model) and "top-secret" not in str(model)
    result = await model.ainvoke([HumanMessage(content="hello")])
    assert isinstance(result, AIMessage)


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
