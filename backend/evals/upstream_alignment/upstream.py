"""Execute installed, locked LangChain/LangGraph/Deep Agents, with an offline model."""

import asyncio
import json
import sys
from copy import deepcopy
from importlib.metadata import distributions, version

from common import cases, next_response, observation
from deepagents import create_deep_agent
from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, HumanInTheLoopMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from pydantic import Field


class ScriptedModel(BaseChatModel):
    case: dict
    observed: list = Field(default_factory=list)

    @property
    def _llm_type(self):
        return "alignment-offline"

    def bind_tools(self, tools, **kwargs):
        return self

    def get_num_tokens_from_messages(self, messages, tools=None):
        # Avoid tokenizer network downloads; token budgeting is outside these cases.
        return sum(len(str(message.content)) // 4 + 1 for message in messages)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        normalized = []
        for message in messages:
            item = {"role": {"human": "user", "ai": "assistant"}.get(message.type, message.type),
                    "content": message.content}
            if getattr(message, "tool_calls", None):
                item["tool_calls"] = message.tool_calls
            if hasattr(message, "tool_call_id"):
                item["tool_call_id"] = message.tool_call_id
            normalized.append(item)
        self.observed.append(deepcopy(normalized))
        content, calls = next_response(self.case, normalized)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(
            content=content, tool_calls=[
                {"id": call["id"], "name": call["name"], "args": call["arguments"]} for call in calls
            ],
        ))])


class Context(AgentMiddleware):
    async def awrap_model_call(self, request, handler):
        return await handler(request.override(
            messages=[*request.messages, SystemMessage(content="alignment-context")],
        ))


class Cached(AgentMiddleware):
    async def awrap_model_call(self, request, handler):
        return AIMessage(content="cached")


async def run(case):
    model = ScriptedModel(case=case)
    executions = []

    @tool
    async def custom_action(value: str) -> str:
        """Return the exact input and record one execution."""
        executions.append(value)
        return value

    stack = []
    if case["kind"] == "context":
        stack.append(Context())
    if case["kind"] == "short_circuit":
        stack.append(Cached())
    if case["kind"] == "approval":
        stack.append(HumanInTheLoopMiddleware(interrupt_on={"custom_action": True}))
    saver = InMemorySaver() if case["kind"] in {"approval", "history"} else None
    factory = create_deep_agent if case["kind"] == "files" else create_agent
    agent = factory(model=model, tools=[custom_action] if case.get("values") else [],
                    middleware=stack, checkpointer=saver)
    config = {"configurable": {"thread_id": case["id"]}, "recursion_limit": 30}
    result = await agent.ainvoke({"messages": [{"role": "user", "content": "run alignment"}]}, config)
    paused = None
    if case["kind"] == "approval":
        paused = bool(result.get("__interrupt__")) and executions == [] and len(model.observed) == 1
        result = await agent.ainvoke(Command(resume={"decisions": [{"type": "approve"}]}), config)
    answer = result["messages"][-1].content
    if case["kind"] == "history":
        history = [snapshot async for snapshot in agent.aget_state_history(config)]
        return {"answer": answer, "has_history": len(history) > 1,
                "has_checkpoint_ids": all(s.config["configurable"].get("checkpoint_id") for s in history)}
    if case["kind"] == "files":
        return {"answer": answer, "model_calls": len(model.observed),
                "written_and_read": answer == "file:alignment-content" and "/alignment.txt" in result["files"]}
    result = observation(answer, model.observed, executions)
    if paused is not None:
        result["paused_before_execution"] = paused
    return result


async def main():
    rows = []
    for case in cases():
        try:
            rows.append({"id": case["id"], "status": "observed", "observation": await run(case)})
        except Exception as exc:
            rows.append({"id": case["id"], "status": "error", "error": f"{type(exc).__name__}: {exc}"})
    print(json.dumps({"packages": {name: version(name) for name in (
        "langchain", "langchain-core", "langgraph", "langgraph-checkpoint", "deepagents", "pydantic",
    )}, "installed_packages": {d.metadata["Name"].lower().replace("_", "-"): d.version for d in distributions()},
        "cases": rows}, ensure_ascii=False), file=sys.stdout)


if __name__ == "__main__":
    asyncio.run(main())
