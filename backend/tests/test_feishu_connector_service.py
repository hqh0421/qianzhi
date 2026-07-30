import json

import pytest

from app.services.feishu_connector_service import (
    FEISHU_DOCUMENT_MAX_CHARS,
    FeishuConnectorService,
)


class FakeWorkspaceConnections:
    def __init__(self):
        self.calls: list[dict[str, str]] = []

    async def get_access_token(self, **kwargs):
        self.calls.append(kwargs)
        return object(), "server-only-feishu-token"


def build_service() -> FeishuConnectorService:
    service = FeishuConnectorService(None)
    service._connections = FakeWorkspaceConnections()
    return service


@pytest.mark.asyncio
async def test_send_message_uses_tenant_token_and_returns_only_safe_metadata() -> None:
    service = build_service()
    requests: list[dict] = []

    async def request_json(**kwargs):
        requests.append(kwargs)
        return {"message_id": "message-a", "chat_id": "chat-a", "create_time": "123"}

    service._request_json = request_json
    result = await service.send_message(
        workspace_id="workspace-a",
        actor_user_id="user-a",
        connection_id="connection-a",
        receive_id_type="chat_id",
        receive_id="chat-a",
        text="项目进展",
    )

    assert service._connections.calls == [
        {
            "workspace_id": "workspace-a",
            "actor_user_id": "user-a",
            "connection_id": "connection-a",
            "provider": "feishu",
        }
    ]
    assert requests == [
        {
            "access_token": "server-only-feishu-token",
            "method": "POST",
            "path": "/im/v1/messages",
            "params": {"receive_id_type": "chat_id"},
            "json_body": {
                "receive_id": "chat-a",
                "msg_type": "text",
                "content": json.dumps(
                    {"text": "项目进展"},
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            },
        }
    ]
    assert result == {"messageId": "message-a", "chatId": "chat-a", "createTime": "123"}
    assert "server-only-feishu-token" not in str(result)


@pytest.mark.asyncio
async def test_send_message_rejects_at_all_before_leasing_a_token() -> None:
    service = build_service()

    with pytest.raises(ValueError, match="@所有人"):
        await service.send_message(
            workspace_id="workspace-a",
            actor_user_id="user-a",
            connection_id="connection-a",
            receive_id_type="chat_id",
            receive_id="chat-a",
            text='<at id="all">所有人</at>',
        )

    assert service._connections.calls == []


@pytest.mark.asyncio
async def test_bitable_actions_escape_ids_bound_pages_and_preserve_idempotency_key() -> None:
    service = build_service()
    requests: list[dict] = []

    async def request_json(**kwargs):
        requests.append(kwargs)
        if kwargs["method"] == "GET":
            return {
                "items": [{"record_id": "record-1", "fields": {"状态": "完成"}}],
                "has_more": True,
                "page_token": "next-page",
                "total": 1,
            }
        return {"record": {"record_id": "record-1", "fields": kwargs["json_body"]["fields"]}}

    service._request_json = request_json
    listed = await service.list_bitable_records(
        workspace_id="workspace-a",
        actor_user_id="user-a",
        connection_id="connection-a",
        app_token="app/token",
        table_id="table id",
        page_size=500,
    )
    created = await service.create_bitable_record(
        workspace_id="workspace-a",
        actor_user_id="user-a",
        connection_id="connection-a",
        app_token="app/token",
        table_id="table id",
        fields={"状态": "完成"},
        client_token="stable-create-key",
    )
    updated = await service.update_bitable_record(
        workspace_id="workspace-a",
        actor_user_id="user-a",
        connection_id="connection-a",
        app_token="app/token",
        table_id="table id",
        record_id="record/id",
        fields={"状态": "已复核"},
        client_token="stable-update-key",
    )

    assert requests[0]["path"] == "/bitable/v1/apps/app%2Ftoken/tables/table%20id/records"
    assert requests[0]["params"] == {"page_size": 100}
    assert requests[1]["params"] == {"client_token": "stable-create-key"}
    assert requests[2]["path"].endswith("/records/record%2Fid")
    assert requests[2]["params"] == {"client_token": "stable-update-key"}
    assert listed["records"] == [{"recordId": "record-1", "fields": {"状态": "完成"}}]
    assert created["recordId"] == "record-1"
    assert updated["fields"] == {"状态": "已复核"}


@pytest.mark.asyncio
async def test_document_read_is_bounded_and_reports_truncation() -> None:
    service = build_service()

    async def request_json(**kwargs):
        assert kwargs["path"] == "/docx/v1/documents/doc%2Fid/raw_content"
        return {"content": "文" * (FEISHU_DOCUMENT_MAX_CHARS + 10)}

    service._request_json = request_json
    result = await service.read_document(
        workspace_id="workspace-a",
        actor_user_id="user-a",
        connection_id="connection-a",
        document_id="doc/id",
    )

    assert len(result["content"]) == FEISHU_DOCUMENT_MAX_CHARS
    assert result["truncated"] is True
    assert result["documentId"] == "doc/id"
