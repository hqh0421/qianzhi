import json
from types import SimpleNamespace

from langchain_core.messages import AIMessage, ToolMessage

from app.core.agent.graph_runtime import GraphRunResult
from app.core.agent.native_response import map_native_run_response


def test_native_success_maps_tools_tokens_errors_and_citations() -> None:
    first = AIMessage(
        content="",
        tool_calls=[{"id": "call-1", "name": "web_search", "args": {"query": "release"}}],
        usage_metadata={"input_tokens": 10, "output_tokens": 4, "total_tokens": 14},
    )
    tool = ToolMessage(
        name="web_search",
        tool_call_id="call-1",
        content=json.dumps(
            {
                "ok": True,
                "summary": "found",
                "data": {"results": [{"title": "Release", "url": "https://example.com", "content": "news"}]},
            }
        ),
    )
    final = AIMessage(
        content=[{"type": "text", "text": "最终答案"}],
        usage_metadata={"input_tokens": 20, "output_tokens": 6, "total_tokens": 26},
    )
    result = GraphRunResult(
        "succeeded",
        {"messages": [first, tool, final], "secret": "must-not-leak"},
        (),
        run_id="run-1",
        thread_id="thread-1",
    )

    response = map_native_run_response(result, model="model-x")

    assert response.content == "最终答案"
    assert response.status == "succeeded"
    assert response.tokens == {"prompt": 30, "completion": 10, "total": 40, "cached": 0}
    assert response.tool_calls[0].arguments == {"query": "release"}
    assert response.citations[0].url == "https://example.com"
    assert response.structured["nativeRunId"] == "run-1"
    assert "secret" not in json.dumps(response.model_dump())


def test_native_waiting_approval_maps_existing_public_card_contract() -> None:
    interrupt = SimpleNamespace(
        id="interrupt-1",
        value={
            "kind": "qianzhi_tool_approval",
            "tool": "file_delete",
            "arguments": {"fileId": "file-1"},
            "approval_key": "key-1",
        },
    )
    result = GraphRunResult(
        "waiting_approval",
        {"messages": []},
        (interrupt,),
        run_id="run-approval",
        thread_id="thread-approval",
    )

    response = map_native_run_response(result, model="model-x")

    assert response.content == "操作已暂停，等待你批准后继续执行。"
    assert response.structured["approvalId"] == "native:thread-approval"
    assert response.structured["nativeInterruptIds"] == ["interrupt-1"]
    assert response.structured["approvalRequests"] == [
        {
            "tool": "file_delete",
            "arguments": {"fileId": "file-1"},
            "approvalKey": "key-1",
            "interruptId": "interrupt-1",
            "approvalId": "native:thread-approval",
            "approvalKeys": ["key-1"],
        }
    ]


def test_native_failed_tool_result_keeps_error_without_failing_projection() -> None:
    result = GraphRunResult(
        "succeeded",
        {
            "messages": [
                AIMessage(
                    content="",
                    tool_calls=[{"id": "call-2", "name": "lookup", "args": {"id": "missing"}}],
                ),
                ToolMessage(
                    name="lookup",
                    tool_call_id="call-2",
                    content=json.dumps({"ok": False, "summary": "not found", "errors": ["missing"]}),
                ),
                AIMessage(content="未找到记录"),
            ]
        },
        (),
    )

    response = map_native_run_response(result, model="model-x")

    assert response.content == "未找到记录"
    assert response.errors == ["missing"]
    assert response.tool_calls[0].result["ok"] is False


def test_native_aborted_result_preserves_public_terminal_status() -> None:
    response = map_native_run_response(
        GraphRunResult(
            status="aborted",
            state={"messages": []},
            interrupts=(),
            run_id="run-timeout",
            thread_id="thread-timeout",
        ),
        model="test-model",
    )

    assert response.status == "aborted"
    assert response.structured["nativeRunId"] == "run-timeout"
