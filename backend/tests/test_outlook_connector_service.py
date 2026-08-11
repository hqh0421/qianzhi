from types import SimpleNamespace

import httpx
import pytest

from app.services.integration_oauth_service import (
    OUTLOOK_MAIL_READ_SCOPE,
    OUTLOOK_MAIL_READWRITE_SCOPE,
    OUTLOOK_MAIL_SEND_SCOPE,
)
from app.services.outlook_connector_service import MESSAGE_BODY_MAX_CHARS, OutlookConnectorService


class FakeOAuthService:
    def __init__(self):
        self.calls: list[dict] = []

    async def get_outlook_access_token(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(id=kwargs["connection_id"]), "outlook-access-token"


@pytest.mark.asyncio
async def test_list_messages_uses_read_scope_search_and_safe_shape() -> None:
    service = OutlookConnectorService(None)
    service._oauth = FakeOAuthService()
    calls: list[tuple[str, dict]] = []

    async def request(_token: str, path: str, params: dict, *, headers=None):
        calls.append((path, params))
        return {
            "value": [
                {
                    "id": "message-a",
                    "conversationId": "conversation-a",
                    "subject": "项目周报",
                    "from": {"emailAddress": {"name": "Alice", "address": "alice@example.com"}},
                    "toRecipients": [{"emailAddress": {"address": "bob@example.com"}}],
                    "bodyPreview": "本周进展",
                    "receivedDateTime": "2026-08-11T01:00:00Z",
                    "hasAttachments": True,
                }
            ],
            "@odata.nextLink": "https://graph.microsoft.com/v1.0/me/messages?$skip=10",
        }

    service._request_json = request
    result = await service.list_messages(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="outlook-a",
        query='project "alpha"',
        max_results=10,
    )

    assert service._oauth.calls[0]["required_scopes"] == (OUTLOOK_MAIL_READ_SCOPE,)
    assert calls[0][0] == "/me/messages"
    assert calls[0][1]["$search"] == '"project \\"alpha\\""'
    assert result["messages"][0]["from"] == "Alice <alice@example.com>"
    assert result["messages"][0]["hasAttachments"] is True
    assert result["nextPageToken"] == "1"
    assert "outlook-access-token" not in str(result)


@pytest.mark.asyncio
async def test_read_message_requests_plain_text_and_truncates_body() -> None:
    service = OutlookConnectorService(None)
    service._oauth = FakeOAuthService()
    calls: list[dict] = []

    async def request(_token: str, _path: str, _params: dict, *, headers=None):
        calls.append(headers or {})
        return {
            "id": "message-a",
            "body": {"contentType": "text", "content": "x" * (MESSAGE_BODY_MAX_CHARS + 1)},
        }

    service._request_json = request
    result = await service.get_message(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="outlook-a",
        message_id="message-a",
    )

    assert calls == [{"Prefer": 'outlook.body-content-type="text"'}]
    assert len(result["bodyText"]) == MESSAGE_BODY_MAX_CHARS
    assert result["bodyTruncated"] is True


@pytest.mark.asyncio
async def test_draft_and_send_use_separate_write_scopes_and_validated_recipients() -> None:
    service = OutlookConnectorService(None)
    service._oauth = FakeOAuthService()
    requests: list[tuple[str, str, dict, bool]] = []

    async def send(method: str, _token: str, path: str, body: dict, *, allow_empty=False):
        requests.append((method, path, body, allow_empty))
        return {"id": "draft-a", "conversationId": "conversation-a"}

    service._send_json = send
    draft = await service.create_draft(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="outlook-a",
        to=["alice@example.com"],
        subject="确认",
        body_text="请确认",
    )
    sent = await service.send_message(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="outlook-a",
        to=["bob@example.com"],
        subject="通知",
        body_text="已完成",
    )

    assert service._oauth.calls[0]["required_scopes"] == (OUTLOOK_MAIL_READWRITE_SCOPE,)
    assert service._oauth.calls[1]["required_scopes"] == (OUTLOOK_MAIL_SEND_SCOPE,)
    assert requests[0][0:2] == ("POST", "/me/messages")
    assert requests[1][0:2] == ("POST", "/me/sendMail")
    assert requests[1][3] is True
    assert draft["draftId"] == "draft-a"
    assert sent == {"accepted": True, "savedToSentItems": True}

    with pytest.raises(ValueError, match="收件人地址无效"):
        OutlookConnectorService._message_payload(
            to=["Alice <alice@example.com>"],
            cc=[],
            bcc=[],
            subject="invalid",
            body_text="invalid",
        )


def test_graph_access_denied_error_is_safe_and_actionable() -> None:
    request = httpx.Request("GET", "https://graph.microsoft.com/v1.0/me/messages")
    response = httpx.Response(
        403,
        request=request,
        json={"error": {"code": "ErrorAccessDenied", "message": "sensitive tenant detail"}},
    )

    error = OutlookConnectorService._graph_error(
        httpx.HTTPStatusError("forbidden", request=request, response=response),
        operation="读取邮件",
    )

    assert "授权范围不足" in str(error)
    assert "sensitive tenant detail" not in str(error)


def test_graph_write_408_and_5xx_outcomes_are_uncertain() -> None:
    assert OutlookConnectorService._write_outcome_uncertain(408)
    assert OutlookConnectorService._write_outcome_uncertain(500)
    assert OutlookConnectorService._write_outcome_uncertain(503)
    assert not OutlookConnectorService._write_outcome_uncertain(400)
    assert not OutlookConnectorService._write_outcome_uncertain(403)
    assert not OutlookConnectorService._write_outcome_uncertain(429)
