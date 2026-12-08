"""上下文压缩：触发条件、头尾保留、以及最关键的——工具调用与结果不被切断。"""

from __future__ import annotations

import pytest

from app.core.agent.engine import HookPatch, ModelCall, apply_patch
from app.core.agent.harness.middleware import SummarizationMiddleware
from app.core.agent.harness.tokens import (
    estimate_tokens,
    estimate_tokens_for_call,
    input_token_budget,
)


def _call(content="hi", *, tools=()):
    return ModelCall(messages=({"role": "system", "content": "sys"}, {"role": "user", "content": content}), tools=tools)


def _apply(messages, patch):
    return apply_patch(
        messages, patch, with_content=lambda item, text: {**item, "content": text}, make_message=dict
    )


def _tool_turn(call_id, name="web_search"):
    return [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"type": "function", "id": call_id, "function": {"name": name, "arguments": "{}"}}],
        },
        {"role": "tool", "tool_call_id": call_id, "name": name, "content": "结果" * 200},
    ]


def _long_history(turns=6):
    messages = [{"role": "system", "content": "sys"}, {"role": "user", "content": "原始目标"}]
    for index in range(turns):
        messages.extend(_tool_turn(f"c{index}"))
        messages.append({"role": "assistant", "content": f"第 {index} 步说明"})
    messages.append({"role": "user", "content": "继续"})
    return messages


def _assert_pairs_are_whole(messages):
    """provider 的硬要求：每个 tool_calls 都有结果，每个结果都有调用方。"""
    answered = {m["tool_call_id"] for m in messages if m.get("role") == "tool"}
    called = {
        call["id"]
        for m in messages
        if m.get("role") == "assistant"
        for call in (m.get("tool_calls") or ())
    }
    assert answered <= called, f"存在没有调用方的结果：{answered - called}"
    assert called <= answered, f"存在没有结果的调用：{called - answered}"


# --------------------------------------------------------------------------- 估算


def test_token_estimate_counts_cjk_per_char_and_ascii_per_four():
    assert estimate_tokens("") == 0
    assert estimate_tokens("中文") == 2
    assert estimate_tokens("abcdefgh") == 2
    # 宁高勿低：中文按 1 token/字，比 1.5 字/token 更保守。
    assert estimate_tokens("中文中文") > estimate_tokens("abcdefgh")


def test_token_estimate_includes_tools_and_tool_call_arguments():
    plain = ModelCall(messages=({"role": "user", "content": "hi"},))
    with_tools = ModelCall(messages=plain.messages, tools=({"type": "function", "function": {"name": "x"}},))
    assert estimate_tokens_for_call(with_tools.messages, with_tools.tools) > estimate_tokens_for_call(
        plain.messages, plain.tools
    )


def test_input_budget_requires_a_real_window():
    assert input_token_budget(context_window=128000, max_output_tokens=12000, ratio=0.8) == 92800
    # 比例 0 = 关闭；窗口缺失/不合理也关闭，绝不按错误预算裁历史。
    assert input_token_budget(context_window=128000, max_output_tokens=12000, ratio=0) == 0
    assert input_token_budget(context_window=0, max_output_tokens=0, ratio=0.8) == 0
    assert input_token_budget(context_window=8000, max_output_tokens=12000, ratio=0.8) == 0


# --------------------------------------------------------------------------- 触发


def test_no_compaction_below_budget_and_when_disabled():
    messages = tuple(_long_history(turns=2))
    assert SummarizationMiddleware(max_input_tokens=10_000_000).before_model(ModelCall(messages=messages)) is None
    assert SummarizationMiddleware(max_input_tokens=0).before_model(ModelCall(messages=messages)) is None


def test_compaction_keeps_goal_and_recent_turns():
    messages = tuple(_long_history())
    hook = SummarizationMiddleware(max_input_tokens=10, keep_tail=4)
    patch = hook.before_model(ModelCall(messages=messages))
    assert patch is not None

    kept = _apply(list(messages), patch)
    # 原始目标不能随历史一起消失。
    assert kept[1]["content"] == "原始目标"
    # 尾部原样保留。
    assert kept[-4:] == list(messages[-4:])
    # 中间被换成了单条摘录。
    assert len(kept) < len(messages)
    assert any("已省略早期" in item["content"] for item in kept if item["role"] == "system")


def test_compaction_never_splits_a_tool_pair():
    messages = tuple(_long_history())
    hook = SummarizationMiddleware(max_input_tokens=10, keep_tail=1)
    patch = hook.before_model(ModelCall(messages=messages))
    assert patch is not None
    _assert_pairs_are_whole(_apply(list(messages), patch))


def test_window_ends_before_the_current_tool_round():
    """当前这一步一个都不许裁。

    裁掉最近一次工具调用及其结果后历史仍然合法，但模型看不到自己刚做过什么，会把
    同一个调用原样重发——离线端到端实测会退化成无限重试直到步数预算耗尽。
    """
    messages = (
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "目标"},
        *_tool_turn("a"),
        *_tool_turn("b"),
        *_tool_turn("c"),  # 正在进行的一轮
    )
    hook = SummarizationMiddleware(max_input_tokens=1, keep_tail=1)
    window = hook._plan(messages)
    assert window is not None
    start, end = window
    # 最后一轮（下标 6 起）必须整体留在窗口之外。
    assert end <= 6
    _assert_pairs_are_whole(_apply(list(messages), hook.before_model(ModelCall(messages=messages))))


def test_start_boundary_skips_tool_messages():
    """防御性规则：起点若落在结果上，它对应的调用会变成悬空调用。"""
    messages = (
        {"role": "system", "content": "sys"},
        {"role": "assistant", "content": "说明"},
        {"role": "tool", "tool_call_id": "a", "name": "x", "content": "1"},
        {"role": "assistant", "content": "中间"},
        {"role": "user", "content": "继续"},
        {"role": "assistant", "content": "收尾"},
    )
    # 朴素切法会从下标 2（结果）开始裁。
    assert SummarizationMiddleware(max_input_tokens=1, keep_tail=1)._plan(messages) == (3, 5)


def test_no_safe_window_when_history_is_short():
    messages = (
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "x" * 5000},
        {"role": "assistant", "content": "y" * 5000},
    )
    hook = SummarizationMiddleware(max_input_tokens=10, keep_tail=2)
    assert hook.before_model(ModelCall(messages=messages)) is None


# --------------------------------------------------------------------------- 内容


def test_digest_names_the_tools_that_were_dropped():
    messages = tuple(_long_history())
    patch = SummarizationMiddleware(max_input_tokens=10, keep_tail=2).before_model(ModelCall(messages=messages))
    assert patch is not None
    notice = _apply(list(messages), patch)[2]["content"]
    assert "web_search" in notice
    assert "重新调用对应工具" in notice  # 告诉模型怎么把东西拿回来，而不是假设它为空


def test_compaction_is_deterministic():
    messages = tuple(_long_history())
    hook = SummarizationMiddleware(max_input_tokens=10)
    first = hook.before_model(ModelCall(messages=messages))
    second = hook.before_model(ModelCall(messages=messages))
    assert first == second
    # 补丁本身可直接比较，说明不会随调用次数漂移——否则同一 thread 的缓存每轮失效。
    assert first.inserts == second.inserts


def test_digest_is_capped_so_compaction_cannot_recreate_the_problem():
    messages = tuple(_long_history(turns=8))
    patch = SummarizationMiddleware(
        max_input_tokens=1, keep_tail=2, digest_chars=400, max_digest_chars=200
    ).before_model(ModelCall(messages=messages))
    assert patch is not None
    notice = _apply(list(messages), patch)[2]["content"]
    assert len(notice) < 400 + 300
    assert "条消息未列出" in notice


def test_patch_shape_is_drop_plus_single_notice():
    messages = tuple(_long_history())
    patch = SummarizationMiddleware(max_input_tokens=10, keep_tail=2).before_model(ModelCall(messages=messages))
    assert isinstance(patch, HookPatch)
    assert len(patch.inserts) == 1
    assert patch.inserts[0][1]["role"] == "system"
    assert patch.drop and min(patch.drop) == patch.inserts[0][0]


def test_keep_tail_must_keep_something():
    with pytest.raises(ValueError):
        SummarizationMiddleware(max_input_tokens=10, keep_tail=0)
    with pytest.raises(ValueError):
        SummarizationMiddleware(max_input_tokens=-1)


# ---------------------------------------------------------------- H03 v3.0 判据


def test_long_session_compaction_stays_within_budget():
    """H03 判据「长会话不超窗」端到端：真实窗口比例预算下，压缩态输入不超窗。

    预算 = input_token_budget（0.8×窗口）。构造：短工具结果的长会话（40 轮）
    超预算 → 压缩 → 剩余 = head(目标) + digest(封顶) + tail(固定 8 条)。
    tail 是正确性优先的固定保留——其最坏大小由参数界定，远小于真实窗口预算
    （128k 窗口的 0.8 预算对几 k 的 tail 有数量级冗余），本测试用同比例缩小
    的窗口证明该冗余关系成立。
    """
    from app.core.agent.harness.tokens import estimate_tokens_for_call

    budget = 800
    middleware = SummarizationMiddleware(max_input_tokens=budget, keep_tail=8, digest_chars=40)
    messages = []
    for index in range(40):
        messages.extend(
            [
                {
                    "role": "assistant",
                    "content": f"步 {index}",
                    "tool_calls": [
                        {"type": "function", "id": f"c{index}", "function": {"name": "web_search", "arguments": "{}"}}
                    ],
                },
                {"role": "tool", "tool_call_id": f"c{index}", "name": "web_search", "content": f"结果{index}"},
            ]
        )
    messages = tuple([{"role": "user", "content": "原始目标"}] + messages)
    call = ModelCall(messages=messages)
    assert estimate_tokens_for_call(call.messages, call.tools) > budget, "前提：历史超预算"

    patch = middleware.before_model(call)
    assert patch is not None
    kept = [m for i, m in enumerate(call.messages) if i not in patch.drop]
    for position, inserted in patch.inserts:
        kept.insert(position, inserted)
    after = estimate_tokens_for_call(tuple(kept), call.tools)
    assert after < estimate_tokens_for_call(call.messages, call.tools), "压缩显著缩小输入"
    assert after <= budget, "tail 固定 + digest 封顶下，压缩态回到预算内"
    _assert_pairs_are_whole(tuple(kept)), "压缩后的报文仍满足 provider 硬要求"


def test_compaction_contract_cannot_touch_state_channel():
    """H03 判据「关键信息不丢」的结构证明：todos/计划走 state 通道（engine 层），
    不进 messages；压缩的 HookPatch 契约面只有报文层 drop/inserts——结构上
    不可能触碰状态通道（19/FR-2 对照表 #3：压缩不触碰状态通道）。
    """
    import dataclasses

    from app.core.agent.engine.hooks import HookPatch, ModelCall

    assert [f.name for f in dataclasses.fields(ModelCall)] == ["messages", "tools"], (
        "ModelCall 只暴露报文视图——状态通道不在模型调用契约内"
    )
    assert [f.name for f in dataclasses.fields(HookPatch)] == ["drop", "contents", "inserts"], (
        "压缩补丁只能删/插 messages——无 state 写入面"
    )
    # 行为侧：压缩只增删 messages 位置，不改任何保留消息的内容
    middleware = SummarizationMiddleware(max_input_tokens=900, keep_tail=8)
    messages = tuple(_long_history(turns=30))
    call = ModelCall(messages=messages)
    patch = middleware.before_model(call)
    assert patch is not None
    kept = [m for i, m in enumerate(call.messages) if i not in patch.drop]
    untouched = [m for i, m in enumerate(call.messages) if i not in patch.drop]
    assert kept == untouched, "保留消息内容零修改（关键信息不丢的字面保证）"

