"""Harness 装配点与规范钩子协议：顺序、补丁语义、以及两条真实护栏。"""

from __future__ import annotations

import asyncio
import json

import pytest
from pydantic import BaseModel

from app.core.agent.engine import (
    AIMessage,
    HookPatch,
    InMemoryCheckpointStore,
    LoopRequest,
    ModelCall,
    apply_hooks,
    apply_patch,
)
from app.core.agent.framework import AgentDefinition, AgentExecutionContext
from app.core.agent.framework.deferred_tools import DeferredToolMiddleware
from app.core.agent.framework.required_plan import RequiredPlanMiddleware
from app.core.agent.harness import create_native_agent
from app.core.agent.harness.middleware import (
    ContextMiddleware,
    PatchToolCallsMiddleware,
    SummarizationMiddleware,
)
from app.core.agent.harness.stack import LAYER_ORDER, build_harness_stack, describe_stack
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry

# --------------------------------------------------------------------------- 协议


def _wire(messages):
    return apply_patch(messages, HookPatch(), with_content=lambda m, t: m, make_message=dict)


def test_patch_replaces_content_in_place_and_keeps_every_other_field():
    messages = [
        {"role": "tool", "tool_call_id": "c1", "name": "t", "content": "long"},
        {"role": "user", "content": "hi"},
    ]
    patched = apply_patch(
        messages,
        HookPatch(contents={0: "short"}),
        with_content=lambda item, text: {**item, "content": text},
        make_message=dict,
    )
    assert patched[0] == {"role": "tool", "tool_call_id": "c1", "name": "t", "content": "short"}
    # 未被修改的消息必须是同一个对象，不能顺手重建。
    assert patched[1] is messages[1]


def test_patch_drop_and_insert_keep_original_index_addressing():
    messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    patched = apply_patch(
        messages,
        HookPatch(drop=frozenset({1}), inserts=((1, {"role": "system", "content": "m"}),)),
        with_content=lambda item, text: item,
        make_message=dict,
    )
    assert [m["content"] for m in patched] == ["s", "m"]


def test_patch_rejects_bounds_violations_instead_of_guessing():
    messages = [{"role": "user", "content": "u"}]
    with pytest.raises(IndexError):
        apply_patch(messages, HookPatch(drop=frozenset({5})), with_content=lambda m, t: m, make_message=dict)
    with pytest.raises(IndexError):
        apply_patch(
            messages,
            HookPatch(inserts=((9, {"role": "system", "content": "x"}),)),
            with_content=lambda m, t: m,
            make_message=dict,
        )


def test_hooks_cannot_fabricate_assistant_messages():
    # 伪造模型发言会改写对话语义；补工具结果则可以，但必须带调用 ID。
    with pytest.raises(ValueError):
        HookPatch(inserts=((0, {"role": "assistant", "content": "x"}),))
    with pytest.raises(ValueError):
        HookPatch(inserts=((0, {"role": "tool", "content": "x"}),))


def test_hooks_run_in_order_and_later_hooks_see_earlier_result():
    seen: list[int] = []

    class Grow:
        name = "grow"
        harness_layer = "context"

        def before_model(self, call):
            seen.append(len(call.messages))
            return HookPatch(inserts=((len(call.messages), {"role": "user", "content": "x"}),))

    request = LoopRequest(messages=({"role": "user", "content": "hi"},))
    result = apply_hooks(request, (Grow(), Grow()))
    # 后一个钩子看到的是前一个改完之后的列表，补丁下标永远相对于「当前」。
    assert seen == [1, 2]
    assert len(result.messages) == 3


# --------------------------------------------------------------------------- 装配


def test_stack_orders_layers_regardless_of_input_order():
    stack = build_harness_stack(
        hooks=(ContextMiddleware(), PatchToolCallsMiddleware()),
        middleware=(DeferredToolMiddleware(upfront_names=("a",), deferred_names=("b",)),),
    )
    # 层序是 repair → structure → context：修复悬空调用最先，结构层居中，
    # 上下文层在后。钩子与中间件交错输出，顺序就是真实执行顺序。
    assert describe_stack(stack) == [
        "hook:patch_tool_calls",
        # describe_stack 是人读口径（Phase 5 起纯字符串），中间件项输出类名。
        "DeferredToolMiddleware",
        "hook:context",
    ]


def test_stack_rejects_unknown_layer_and_duplicates():
    class Stray:
        name = "stray"
        harness_layer = "nowhere"

        def before_model(self, call):
            return None

    with pytest.raises(ValueError, match="unknown harness_layer"):
        build_harness_stack(hooks=(Stray(),))
    with pytest.raises(ValueError, match="Duplicate"):
        build_harness_stack(hooks=(ContextMiddleware(), ContextMiddleware()))


def test_plan_contract_sits_in_the_structure_layer():
    assert "structure" in LAYER_ORDER
    stack = build_harness_stack(middleware=(RequiredPlanMiddleware(),))
    assert describe_stack(stack) == ["RequiredPlanMiddleware"]


# --------------------------------------------------------------------------- 悬空调用


def test_dangling_tool_call_gets_a_result_instead_of_a_provider_error():
    hook = PatchToolCallsMiddleware()
    call = ModelCall(
        messages=(
            {"role": "user", "content": "下单"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "type": "function",
                        "id": "call-1",
                        "function": {"name": "write_order", "arguments": "{}"},
                    }
                ],
            },
        )
    )
    patch = hook.before_model(call)
    assert patch is not None
    patched = apply_patch(call.messages, patch, with_content=lambda m, t: m, make_message=dict)
    assert patched[-1]["role"] == "tool"
    assert patched[-1]["tool_call_id"] == "call-1"
    assert patched[-1]["name"] == "write_order"
    assert "did not complete" in patched[-1]["content"]
    # 纯函数：同一份历史每次补出同样的字节，不会每轮换前缀。
    assert hook.before_model(call) == patch


def test_partial_tool_results_are_completed_not_duplicated():
    hook = PatchToolCallsMiddleware()
    call = ModelCall(
        messages=(
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {"type": "function", "id": "a", "function": {"name": "x", "arguments": "{}"}},
                    {"type": "function", "id": "b", "function": {"name": "y", "arguments": "{}"}},
                ],
            },
            {"role": "tool", "tool_call_id": "a", "name": "x", "content": "done"},
            {"role": "user", "content": "继续"},
        )
    )
    patch = hook.before_model(call)
    assert patch is not None
    assert [position for position, _ in patch.inserts] == [2]
    assert [message["tool_call_id"] for _, message in patch.inserts] == ["b"]


def test_valid_history_produces_no_patch():
    hook = PatchToolCallsMiddleware()
    call = ModelCall(
        messages=(
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {"type": "function", "id": "a", "function": {"name": "x", "arguments": "{}"}},
                ],
            },
            {"role": "tool", "tool_call_id": "a", "name": "x", "content": "done"},
        )
    )
    assert hook.before_model(call) is None


# --------------------------------------------------------------------------- 端到端


class _FakeChatModel:
    """自研协议的桩模型：循环调 ainvoke；脚本化逻辑保留在 _generate。

    类属性里的 list/dict/set 默认值会按实例深拷贝，避免多个用例共享同一个
    可变默认（对齐原 pydantic 字段的行为）。
    """

    def __init__(self, **kwargs):
        import copy
        import typing

        # ClassVar 注解的类属性是跨用例共享的记录面（如 bind_tools 的 observed），
        # 不按实例深拷贝——对齐 pydantic 时代 ClassVar 不进实例字段的语义。
        class_vars = {
            name
            for klass in type(self).__mro__
            for name, hint in (getattr(klass, "__annotations__", None) or {}).items()
            if (isinstance(hint, str) and "ClassVar" in hint) or typing.get_origin(hint) is typing.ClassVar
        }
        for name, default in vars(type(self)).items():
            if name.startswith("_") or name in class_vars:
                continue
            if isinstance(default, (list, dict, set)) and not callable(default):
                setattr(self, name, copy.deepcopy(default))
        for key, value in kwargs.items():
            setattr(self, key, value)

    def model_copy(self, *, update=None, deep=False):
        clone = object.__new__(type(self))
        clone.__dict__.update(self.__dict__)
        if update:
            for key, value in update.items():
                setattr(clone, key, value)
        return clone

    async def ainvoke(self, messages, **kwargs):
        return self._generate(messages)
class Query(BaseModel):
    query: str


class RecordingModel(_FakeChatModel):
    """先调一次工具，再作答；记录每次调用收到的消息，用于断言线上报文。"""

    seen: list = []
    rounds: int = 1

    @property
    def _llm_type(self):
        return "harness-stack-test"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(list(messages))
        done = sum(1 for message in messages if message.type == "tool")
        if done >= self.rounds:
            return AIMessage(content="done")
        return AIMessage(
            content="",
            tool_calls=[{"id": f"c{done + 1}", "name": "web_search", "args": {"query": "x"}}],
        )


def _agent(model, stack, *, tool_names=("web_search",), summary="ok"):
    executions: list = []

    async def search(payload, session):
        executions.append(payload)
        return AgentToolExecutionResult(ok=True, summary=summary)

    registry = AgentToolRegistry()
    definition_tool = AgentToolDefinition(
        name="web_search",
        title="Search",
        description="Search",
        category="research",
        input_model=Query,
        executor=search,
    )
    registry.register(definition_tool)
    runtime = create_native_agent(
        AgentDefinition(name="stacked", tools=tool_names),
        model=model,
        tools=[definition_tool],
        checkpointer=InMemoryCheckpointStore(),
        revision="harness-stack-test-v1",
        middleware=stack.middleware,
        hooks=stack.hooks,
    )
    return runtime, executions


def _context():
    return AgentExecutionContext(workspace_id="w", conversation_id="c", actor_user_id="u", session=object())


def test_hooks_keep_usage_metadata_when_replacing_content():
    """换 content 不许重建消息：一重建就丢计费元数据，缓存命中率随之归零。"""

    class Rewrite:
        name = "rewrite"
        harness_layer = "context"

        def before_model(self, call):
            return HookPatch(contents={0: "short"})

    message = AIMessage(
        content="y" * 50,
        usage_metadata={"input_tokens": 10, "output_tokens": 2, "total_tokens": 12},
    )
    patched = apply_hooks(LoopRequest(messages=(message,)), (Rewrite(),))
    assert patched.messages[0].content == "short"
    assert patched.messages[0].usage_metadata == {
        "input_tokens": 10,
        "output_tokens": 2,
        "total_tokens": 12,
    }


def test_oversized_tool_result_is_bounded_for_the_model_but_kept_in_state():
    big = json.dumps({"ok": True, "summary": "x" * 20000}, ensure_ascii=False)
    model = RecordingModel(seen=[])
    runtime, executions = _agent(
        model, build_harness_stack(hooks=(ContextMiddleware(max_tool_chars=1000),)), summary=big
    )
    result = asyncio.run(runtime.run([{"role": "user", "content": "查一下"}], context=_context()))

    assert executions, "工具必须真的执行过"
    tool_contents = [str(message.content) for message in model.seen[-1] if message.type == "tool"]
    assert len(tool_contents[0]) <= 1000 and "已省略" in tool_contents[0]
    kept = [message for message in result.state["messages"] if message.type == "tool"]
    assert len(kept[0].content) > 20000


def test_compaction_runs_inside_the_real_graph_and_keeps_tool_pairs_whole():
    big = json.dumps({"ok": True, "summary": "x" * 20000}, ensure_ascii=False)
    model = RecordingModel(seen=[], rounds=2)
    runtime, _ = _agent(
        model,
        build_harness_stack(
            hooks=(SummarizationMiddleware(max_input_tokens=200, keep_tail=1),)
        ),
        summary=big,
    )
    asyncio.run(runtime.run([{"role": "user", "content": "查两次"}], context=_context()))

    last = model.seen[-1]
    assert any("已省略早期" in str(message.content) for message in last), "超过预算后必须触发压缩"
    # 压缩后历史必须仍然合法：每个结果都有调用方，每个调用都有结果。
    answered = {message.tool_call_id for message in last if message.type == "tool"}
    called = {
        call["id"] for message in last for call in (getattr(message, "tool_calls", None) or ())
    }
    assert answered and answered == called


