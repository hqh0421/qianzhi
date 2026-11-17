"""Run: python -m examples.graph_harness (requires the agent runtime dependencies; offline)."""

import asyncio

from pydantic import BaseModel

from app.core.agent.engine import AIMessage, ChatModelBase, InMemoryCheckpointStore
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.harness import create_native_agent
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult


class DemoModel(ChatModelBase):
    @property
    def _llm_type(self):
        return "offline-harness-example"

    def bind_tools(self, tools, **kwargs):
        return self

    async def ainvoke(self, messages, stop=None, run_manager=None, **kwargs):
        if any(message.type == "tool" for message in messages):
            answer = AIMessage(content="已完成经过审批的演示操作。")
        else:
            answer = AIMessage(content="", tool_calls=[{
                "name": "demo_action", "args": {"value": "example"}, "id": "example-call",
            }])
        return answer


class Input(BaseModel):
    value: str


async def main():
    executions = []

    async def execute(payload, session):
        executions.append(payload["value"])
        return AgentToolExecutionResult(ok=True, summary=payload["value"])

    agent = create_native_agent(
        AgentDefinition(name="native-demo", tools=("demo_action",)), model=DemoModel(),
        tools=[AgentToolDefinition(
            name="demo_action", title="Demo", description="Record an in-memory demonstration action",
            category="harness", input_model=Input, executor=execute, requires_approval=True,
        )],
        checkpointer=InMemoryCheckpointStore(), revision="demo-v1",
    )
    context = AgentExecutionContext(workspace_id="demo", conversation_id="demo-run", actor_user_id="demo-user")
    pending = await agent.run([{"role": "user", "content": "执行演示操作"}], context=context)
    assert pending.status == "waiting_approval" and executions == []
    # Only this offline demonstration approves automatically. A real host waits for the authenticated user's decision.
    result = await agent.resume({item.id: "approve" for item in pending.interrupts}, context=context)
    assert result.status == "succeeded" and executions == ["example"]
    assert len(await agent.history(context=context)) > 1
    print(result.content)
    return result


if __name__ == "__main__":
    asyncio.run(main())
