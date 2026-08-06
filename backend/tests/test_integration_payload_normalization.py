import pytest

from app.core.agent.tools.edit_workflow.builders import _create_block_from_params
from app.core.agent.tools.payload_normalization import normalize_payload_for_input_model
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.nodes.base import NodeExecutionContext
from app.core.nodes.handlers._tool import ToolNodeHandler
from app.services.integration_action_binding_service import (
    DingTalkSendGroupMessageInput,
    FeishuSendMessageInput,
    GmailComposeInput,
)


def test_gmail_workflow_payload_uses_schema_keys_and_array_recipient() -> None:
    normalized = normalize_payload_for_input_model(
        {
            "To": "hqhsec@gmail.com",
            "Subject": "测试 Gmail 邮件",
            "Bodytext": "测试 Gmail 邮件发送",
        },
        GmailComposeInput,
    )

    assert normalized == {
        "to": ["hqhsec@gmail.com"],
        "subject": "测试 Gmail 邮件",
        "bodyText": "测试 Gmail 邮件发送",
    }
    GmailComposeInput.model_validate(normalized)
    schema = GmailComposeInput.model_json_schema()
    assert schema["properties"]["bodyText"]["title"] == "邮件正文"
    assert schema["properties"]["to"]["title"] == "收件人"


def test_edit_workflow_keeps_integration_tool_payload() -> None:
    skipped: list[dict] = []
    validation_errors: list[dict] = []

    node = _create_block_from_params(
        "send_gmail",
        {
            "type": "tool",
            "name": "发送 Gmail 邮件",
            "config": {
                "tool": "gmail_send_message_connection",
                "payload": {
                    "to": ["{{start.to}}"],
                    "subject": "{{start.subject}}",
                    "bodyText": "当前时间：{{current_time.datetime}}\\n{{start.bodyText}}",
                },
            },
        },
        skipped,
        validation_errors,
    )

    assert skipped == []
    assert validation_errors == []
    assert node["config"]["payload"]["to"] == ["{{start.to}}"]
    assert node["config"]["payload"]["bodyText"].endswith("{{start.bodyText}}")


@pytest.mark.parametrize(
    ("input_model", "payload", "expected"),
    [
        (
            FeishuSendMessageInput,
            {"Receiveidtype": "email", "Receiveid": "person@example.com", "Text": "测试"},
            {"receiveIdType": "email", "receiveId": "person@example.com", "text": "测试"},
        ),
        (
            DingTalkSendGroupMessageInput,
            {"Robotcode": "robot-1", "Openconversationid": "cid-1", "Title": "标题", "Text": "正文"},
            {"robotCode": "robot-1", "openConversationId": "cid-1", "title": "标题", "text": "正文"},
        ),
    ],
)
def test_other_plugin_payloads_accept_display_key_variations(input_model, payload, expected) -> None:
    normalized = normalize_payload_for_input_model(payload, input_model)

    assert normalized == expected
    input_model.model_validate(normalized)


@pytest.mark.asyncio
async def test_tool_node_normalizes_payload_and_injects_trusted_actor(monkeypatch) -> None:
    captured: dict = {}
    registry = AgentToolRegistry()

    async def executor(payload, _session):
        captured.update(payload)
        return AgentToolExecutionResult(ok=True, summary="已发送")

    registry.register(
        AgentToolDefinition(
            name="gmail_send_message_connection",
            title="发送 Gmail 邮件",
            description="测试",
            category="integration",
            input_model=GmailComposeInput,
            executor=executor,
            params={"approvalMode": "always"},
        )
    )

    async def load_registry(**_kwargs):
        return registry

    monkeypatch.setattr(
        "app.core.agent.dynamic_tools.registry_provider.load_agent_tool_registry",
        load_registry,
    )
    context = NodeExecutionContext(
        node={
            "id": "send",
            "type": "tool",
            "config": {
                "tool": "gmail_send_message_connection",
                "payload": {"To": "hqhsec@gmail.com", "Subject": "测试", "Bodytext": "正文"},
            },
        },
        workflow={"edges": []},
        user_input="",
        step_outputs={},
        variables={},
        workspace_id="workspace-1",
        actor_user_id="user-1",
        workflow_approval_granted=True,
    )

    result = await ToolNodeHandler().execute(context)

    assert result.status == "succeeded"
    assert captured["to"] == ["hqhsec@gmail.com"]
    assert captured["body_text"] == "正文"
    assert captured["actor_user_id"] == "user-1"
