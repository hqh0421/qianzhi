"""Run from backend: python -m examples.harness_agent (no network or database needed)."""

import asyncio

from pydantic import BaseModel

from app.core.agent.harness import AgentDefinition, create_agent_from_definition
from app.core.agent.harness.middleware import ContextMiddleware
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult


class QuoteInput(BaseModel):
    symbol: str = "USD/CNY"


async def read_quote(payload, session):
    return AgentToolExecutionResult(ok=True, summary=f"演示报价：{payload['symbol']} 7.10（非实时行情）")


async def main():
    agent = create_agent_from_definition(
        AgentDefinition(name="quote-demo", tools=("demo_quote",)),
        tools=[AgentToolDefinition(
            name="demo_quote", title="演示报价", description="读取固定演示数据", category="harness",
            input_model=QuoteInput, executor=read_quote, defer_loading=False,
        )],
        middleware=[ContextMiddleware(memory="用中文回答，并标明演示数据。")],
    )

    # Only replace the model boundary for deterministic, offline demonstration.
    # Production hosts supply an authenticated AgentExecutionContext with model config.
    async def demo_model(messages, *args, **kwargs):
        if any(message.get("role") == "tool" for message in messages):
            return "已读取 USD/CNY 演示报价；这是固定测试数据。", {}, [], "stop"
        return "", {}, [{"id": "quote-1", "name": "demo_quote", "arguments": {}}], "tool_calls"

    agent.runtime._call_model_streaming = demo_model
    result = await agent.run([{"role": "user", "content": "查询演示报价"}])
    assert result.status == "succeeded" and result.tool_calls[0].name == "demo_quote"
    print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    asyncio.run(main())
