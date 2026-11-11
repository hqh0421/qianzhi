"""Run: python -m examples.platform_environment (requires the agent runtime dependencies; offline-capable).

演示高码宿主如何在原生 Harness 路径上把平台能力装配成按运行配额的统一环境：
`create_native_agent` 的工具列表由宿主显式提供，环境后端在其上包装
配额执行器并附加 `run_code`（平台隔离代码沙箱）。

- 沙箱可用时：`run_code` 真实执行并返回结果与配额消耗；
- 沙箱不可用/禁用时：返回确定性失败 Observation（运行不崩溃）。

注意边界：legacy 运行时会自动装载平台静态注册表，向其注入同名包装工具会触发
"工具替换冲突"保护；环境后端面向宿主显式供工具的原生高码路径，或不含同名
工具的独立注册表。
"""

import asyncio

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel, ConfigDict

from app.core.agent.dynamic_tools.registry_provider import create_static_agent_tool_registry
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.harness import create_native_agent
from app.core.agent.harness.backends import EnvironmentQuota, PlatformEnvironmentBackend
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult


class DemoModel(BaseChatModel):
    @property
    def _llm_type(self):
        return "offline-environment-example"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if any(message.type == "tool" for message in messages):
            answer = AIMessage(content="已通过环境后端完成代码执行；结果见工具 Observation。")
        else:
            answer = AIMessage(content="", tool_calls=[{
                "name": "run_code",
                "args": {
                    "language": "python",
                    "code": 'def main(input):\n    return {"echo": input["text"][::-1]}',
                    "input_data": {"text": "千智环境后端"},
                },
                "id": "code-call-1",
            }])
        return ChatResult(generations=[ChatGeneration(message=answer)])


class TextInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = ""


async def main():
    registry = create_static_agent_tool_registry()
    try:
        backend = PlatformEnvironmentBackend(
            registry,
            quota=EnvironmentQuota(max_file_operations=10, max_code_executions=3),
            file_tool_names=(),
            network_tool_names=(),
        )
    except ValueError as exc:
        # 沙箱被禁用属于配置级拒绝；演示退化为纯记录工具环境。
        print(f"代码执行环境不可用（{exc}），降级为无代码环境。")
        backend = None

    tools = []
    names = []

    async def record_text(payload, session):
        return AgentToolExecutionResult(ok=True, summary=f"已记录：{payload['text']}")

    tools.append(AgentToolDefinition(
        name="record_text", title="Record", description="记录一段演示文本",
        category="harness", input_model=TextInput, executor=record_text, defer_loading=False,
    ))
    names.append("record_text")
    if backend is not None:
        tools.extend(backend.list_tools())
        names.extend(tool.name for tool in backend.list_tools())

    agent = create_native_agent(
        AgentDefinition(name="environment-demo", tools=tuple(names)),
        model=DemoModel(),
        tools=tools,
        checkpointer=InMemorySaver(),
        revision="environment-demo-v1",
    )
    context = AgentExecutionContext(workspace_id="demo", conversation_id="environment-demo", actor_user_id="demo-user")
    result = await agent.run([{"role": "user", "content": "用沙箱把字符串倒序"}], context=context)
    assert result.status == "succeeded", [event.model_dump() for event in result.events if event.status == "failed"]
    tool_events = [event for event in result.events if event.type == "tool"]
    for event in tool_events:
        print(f"{event.name}: {event.status}")
    if backend is not None:
        print("本次运行配额消耗:", backend.budget_snapshot())
    print(result.content)
    return result


if __name__ == "__main__":
    asyncio.run(main())
