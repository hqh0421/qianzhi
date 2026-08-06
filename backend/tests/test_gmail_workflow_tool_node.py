import json

from app.core.nodes.base import NodeExecutionContext
from app.core.nodes.handlers._tool import ToolNodeHandler
from app.core.nodes.utils import build_node_inputs


def test_tool_node_renders_gmail_payload_from_datetime_output() -> None:
    node = {
        "id": "send_gmail",
        "title": "发送 Gmail 测试邮件",
        "type": "tool",
        "config": {
            "tool": "gmail_send_message",
            "payload": {
                "to": ["recipient@example.com"],
                "subject": "测试 Gmail 邮件",
                "bodyText": "当前时间：{{current_time.datetime}}\\n测试 Gmail 邮件发送",
            },
        },
    }
    inputs = build_node_inputs(
        node=node,
        workflow={"edges": []},
        user_input="",
        step_outputs={"current_time": json.dumps({"datetime": "2026-08-06 10:45:00"})},
        variables={},
    )
    context = NodeExecutionContext(
        node=node,
        workflow={"edges": []},
        user_input="",
        step_outputs={},
        variables={},
        inputs=inputs,
        workspace_id="workspace-1",
    )

    config = ToolNodeHandler().resolved_config(context)

    assert ToolNodeHandler()._build_payload(config, context) == {
        "to": ["recipient@example.com"],
        "subject": "测试 Gmail 邮件",
        "bodyText": "当前时间：2026-08-06 10:45:00\\n测试 Gmail 邮件发送",
    }
