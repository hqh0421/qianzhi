"""Provider 线上格式金标准：锁住「发出去的字节」，不是锁住「数据结构」。

为什么需要这份测试
------------------
前缀缓存按 (tools, system, messages) 的**连续字节**匹配。所以这里断言的不是
「解析出来的结构一样」，而是「重新序列化后的文本一模一样」——包括：

* assistant 消息里 ``tool_calls`` 排在 ``content`` **之前**（上游的真实键序）；
* ``arguments`` 是 JSON **字符串**，且用 ``", "`` / ``": "`` 这种带空格的默认分隔符；
* 工具的 ``parameters`` 里 ``properties`` → ``required`` → ``type`` 的顺序；
* ``usage_metadata`` **不得**出现在线上报文里（token 数随运行变化，一旦混进前缀，
  缓存每轮都会失效——这条是显式不变量，不是巧合）。

去 LangGraph 依赖的 Phase 1 要自己实现这套序列化，唯一的验收口径就是这份文件
不许有 diff。改它等于宣布"存量会话的缓存全部作废"，必须是显式决定，不能是
顺手改绿。

维护方式
--------
需要重建基线时：``UPDATE_AGENT_WIRE_GOLDEN=1 pytest tests/test_agent_wire_golden.py``，
然后**必须**逐条 review ``git diff`` 再提交。这不是「跑一下就自动修好」的开关。
"""

from __future__ import annotations

import json
import os
from enum import Enum
from pathlib import Path

import pytest
from pydantic import BaseModel, Field

from app.core.agent.engine import (
    AIMessage,
    HostTool,
    HumanMessage,
    SystemMessage,
    ToolMessage,
    to_openai_messages,
    to_openai_tool,
)

GOLDEN_PATH = Path(__file__).parent / "fixtures" / "agent_openai_wire_golden.json"


class Priority(str, Enum):
    low = "low"
    high = "high"


class DateRange(BaseModel):
    start: str = Field(description="开始日期，ISO 8601")
    end: str = Field(description="结束日期，ISO 8601")


class QueryOrdersInput(BaseModel):
    """嵌套 + 枚举 + 默认值 + 必填，尽量覆盖 schema 序列化的易变点。"""

    range: DateRange = Field(description="查询区间")
    priority: Priority = Field(default=Priority.low, description="订单优先级")
    limit: int = Field(default=10, description="返回条数")
    keyword: str | None = Field(default=None, description="可选关键词")


class PingInput(BaseModel):
    """扁平 schema：验证没有嵌套时不会多出 $defs 或 required 空数组。"""

    host: str = Field(description="目标主机")


async def _query_orders(
    range: DateRange,
    priority: Priority = Priority.low,
    limit: int = 10,
    keyword: str | None = None,
):
    raise NotImplementedError


def _order_tool() -> HostTool:
    return HostTool(
        name="query_orders",
        description="按条件查询订单",
        args_schema=QueryOrdersInput,
        coroutine=_query_orders,
    )


async def _ping(host: str):
    raise NotImplementedError


def _conversation() -> list:
    """一段包含并行工具调用的真实形状会话（系统提示 / 用户 / 工具调用 / 结果 / 收尾）。"""
    return [
        SystemMessage(content="你是千智助手，回答需给出依据。"),
        {"role": "user", "content": "查一下 11 月 11 日的高优先级订单"},
        AIMessage(
            content="",
            tool_calls=[
                {"id": "call_a1", "name": "query_orders", "args": {"range": "2026-11-11", "limit": 10}},
                {"id": "call_a2", "name": "query_orders", "args": {"keyword": "急单"}},
            ],
        ),
        ToolMessage(
            content=json.dumps({"ok": True, "data": {"count": 3}}, ensure_ascii=False),
            tool_call_id="call_a1",
            name="query_orders",
        ),
        ToolMessage(
            content=json.dumps({"ok": False, "summary": "关键词无匹配"}, ensure_ascii=False),
            tool_call_id="call_a2",
            name="query_orders",
        ),
        AIMessage(content="11 月 11 日有 3 笔高优先级订单。"),
    ]


def _multimodal() -> list:
    return [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "看这张报表截图"},
                {"type": "image_url", "image_url": {"url": "https://static.example.com/report.png"}},
            ],
        }
    ]


def _matrix() -> dict:
    """逐条钉住容易写错的转换规则；每条都是「上游这么干，我们也得这么干」。

    这些形状不都在生产链路上高频出现，但都是**会被写错**的地方：写错不报错，
    只是悄悄换了字节，缓存静默失效。所以宁可钉死。
    """
    return {
        # name 只在有值时出现，且排在 content 之前
        "human_with_name": to_openai_messages([HumanMessage(content="hi", name="alice")]),
        # 工具消息没有 name 时不得输出空 name 字段
        "tool_without_name": to_openai_messages([ToolMessage(content="x", tool_call_id="c1")]),
        # 全文本块列表会被拼成单个字符串，块之间用换行连接
        "system_text_blocks": to_openai_messages(
            [SystemMessage(content=[{"type": "text", "text": "a"}, {"type": "text", "text": "b"}])]
        ),
        # 只要出现非文本块，就保留块列表整体，不再拼接
        "human_text_and_image": to_openai_messages(
            [
                HumanMessage(
                    content=[
                        {"type": "text", "text": "a"},
                        {"type": "image_url", "image_url": {"url": "u"}},
                    ]
                )
            ]
        ),
        # 直接传 OpenAI 形状的 dict（子代理与单跑入口就是这么传的）
        "dict_input": to_openai_messages([{"role": "user", "content": "x", "name": "n"}]),
        # ToolMessage.status 与 message.id 属于内核记账信息，不进线上报文
        "tool_error_status_metadata": to_openai_messages(
            [ToolMessage(content="bad", tool_call_id="c1", name="t", status="error", id="m1")]
        ),
    }


def _flat_tool() -> HostTool:
    return HostTool(
        name="ping",
        description="连通性探测",
        args_schema=PingInput,
        coroutine=_ping,
    )


def _current_wire() -> dict:
    return {
        "conversation": to_openai_messages(_conversation()),
        "multimodal": to_openai_messages(_multimodal()),
        "matrix": _matrix(),
        "tool_schema": to_openai_tool(_order_tool()),
        "tool_schema_flat": to_openai_tool(_flat_tool()),
        # 已是 OpenAI 形状的 dict 工具：parameters 必须**原样透传**（连 title 都不剥），
        # 只有宿主工具对象才走 Pydantic 规范化路径。
        "tool_schema_dict": to_openai_tool(
            {"name": "search", "description": "检索", "parameters": PingInput.model_json_schema()}
        ),
    }


def _dump(value) -> str:
    """固定缩进与键序的文本表示；键序由 dict 插入顺序决定，正是要锁的东西。"""
    return json.dumps(value, ensure_ascii=False, indent=2)


def _write_golden() -> None:
    GOLDEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    GOLDEN_PATH.write_text(_dump(_current_wire()) + "\n", encoding="utf-8")


@pytest.fixture(scope="module")
def golden() -> dict:
    # 重建基线放在 fixture 里而不是单独一个测试：测试执行顺序不该决定基线是否存在。
    if os.environ.get("UPDATE_AGENT_WIRE_GOLDEN") == "1":
        _write_golden()
    return json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))


def test_golden_fixture_exists():
    # 缺基线时应该红在「文件不存在」，而不是让三个用例静默跳过——后者会让
    # Phase 1 误以为自己在守缓存，其实什么都没守。
    assert GOLDEN_PATH.exists(), f"缺少线上格式基线：{GOLDEN_PATH}"


class TestWireFormatGolden:
    def test_conversation_bytes_are_unchanged(self, golden):
        assert _dump(_current_wire()["conversation"]) == _dump(golden["conversation"])

    def test_multimodal_bytes_are_unchanged(self, golden):
        assert _dump(_current_wire()["multimodal"]) == _dump(golden["multimodal"])

    def test_transform_rule_matrix_is_unchanged(self, golden):
        # 逐条比而不是整块比：失败时一眼看出是哪条规则被改了。
        actual = _current_wire()["matrix"]
        for name, expected in golden["matrix"].items():
            assert _dump(actual[name]) == _dump(expected), f"转换规则被改动：{name}"

    def test_tool_schema_bytes_are_unchanged(self, golden):
        assert _dump(_current_wire()["tool_schema"]) == _dump(golden["tool_schema"])

    def test_flat_tool_schema_bytes_are_unchanged(self, golden):
        assert _dump(_current_wire()["tool_schema_flat"]) == _dump(golden["tool_schema_flat"])

    def test_dict_tool_schema_bytes_are_unchanged(self, golden):
        assert _dump(_current_wire()["tool_schema_dict"]) == _dump(golden["tool_schema_dict"])


class TestDeliberateDivergence:
    """与上游不一致、且是**故意**的两处。列出来是为了让「不一样」有据可查。"""

    def test_titles_are_stripped_inside_anyof_branches_too(self):
        # 上游剥 title 不彻底：属性直接 $ref 到嵌套模型时剥，但 Optional[Nested]
        # 展开成 anyOf 之后内联的分支会把 title 留下。这是它实现路径的副产品。
        # 这里统一剥干净——照抄不一致，下次有人"顺手修一下"就会静默换掉字节。
        class Inner(BaseModel):
            a: str = Field(description="A")

        class Outer(BaseModel):
            inner: Inner | None = Field(default=None, description="可选内层")

        async def _run(inner=None):
            raise NotImplementedError

        tool = HostTool(name="opt", description="可选嵌套", args_schema=Outer, coroutine=_run)
        parameters = to_openai_tool(tool)["function"]["parameters"]
        assert "title" not in json.dumps(parameters)


class TestResidualUpstreamWarts:
    """上游留下的毛病：记录清楚「它在哪一层」，防止有人跑到 wire 里瞎修。"""

    def test_dict_content_is_coerced_by_the_message_class_not_by_wire(self):
        # dict 形式的 content 在 ToolMessage 构造时就被转成了 Python repr 字符串
        # （"{'ok': True}"，既非 JSON 也不合法），根本到不了序列化层。本项目工具
        # 一律返回 json.dumps 字符串，这条路径不成立；等 Phase 3 自研消息类时
        # 一并修掉。断言现状是为了别让人误以为已经修好了。
        message = ToolMessage(content={"ok": True}, tool_call_id="c1", name="t")
        assert message.content == "{'ok': True}"
        assert to_openai_messages([message])[0]["content"] == "{'ok': True}"


class TestPrefixCacheInvariants:
    """这组不是快照，是「一旦违反就必然打穿缓存」的硬约束。"""

    def test_usage_metadata_never_reaches_the_wire(self):
        message = AIMessage(
            content="hi",
            usage_metadata={
                "input_tokens": 10,
                "output_tokens": 2,
                "total_tokens": 12,
                "input_token_details": {"cache_read": 8},
            },
        )
        wire = to_openai_messages([message])[0]
        assert wire == {"role": "assistant", "content": "hi"}
        assert "usage" not in json.dumps(wire)

    def test_tool_call_arguments_are_a_json_string_not_an_object(self):
        # provider 协议要求字符串；若是对象，不同 SDK 的紧凑/带空格序列化会产生
        # 不同字节，同一段历史在两次运行间就匹配不上缓存前缀。
        wire = to_openai_messages([AIMessage(content="", tool_calls=[{"id": "c1", "name": "t", "args": {"x": 1}}])])[0]
        arguments = wire["tool_calls"][0]["function"]["arguments"]
        assert isinstance(arguments, str)
        assert json.loads(arguments) == {"x": 1}

    def test_assistant_key_order_is_tool_calls_then_content(self):
        # 键序而不是键集合：上游就是这个顺序，换个顺序等于换前缀。
        wire = to_openai_messages([AIMessage(content="", tool_calls=[{"id": "c1", "name": "t", "args": {}}])])[0]
        assert list(wire) == ["role", "tool_calls", "content"]

    def test_plain_messages_keep_role_first(self):
        wire = to_openai_messages([SystemMessage(content="s"), {"role": "user", "content": "u"}])
        assert [list(item) for item in wire] == [["role", "content"], ["role", "content"]]

    def test_empty_assistant_content_is_preserved_not_dropped(self):
        # 省略空 content 会少一个字段，字节就变了；必须显式保留空串。
        wire = to_openai_messages([AIMessage(content="", tool_calls=[{"id": "c1", "name": "t", "args": {}}])])
        assert wire[0]["content"] == ""
