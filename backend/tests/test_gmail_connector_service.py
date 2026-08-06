from base64 import urlsafe_b64decode, urlsafe_b64encode
from email import policy
from email.parser import BytesParser
from types import SimpleNamespace

import httpx
import pytest

from app.schemas.integration_connection import GmailMessageListResponse
from app.services.gmail_connector_service import GmailConnectorService
from app.services.integration_oauth_service import GMAIL_COMPOSE_SCOPE, GMAIL_SEND_SCOPE


class FakeOAuthService:
    def __init__(self):
        self.calls: list[dict[str, str]] = []

    async def get_gmail_access_token(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(id=kwargs["connection_id"]), "access-token-kept-server-side"


def test_gmail_api_disabled_error_has_actionable_remediation() -> None:
    request = httpx.Request("GET", "https://gmail.googleapis.com/gmail/v1/users/me/profile")
    response = httpx.Response(
        403,
        request=request,
        json={
            "error": {
                "status": "PERMISSION_DENIED",
                "errors": [{"reason": "accessNotConfigured"}],
                "details": [{"reason": "SERVICE_DISABLED"}],
            }
        },
    )
    error = GmailConnectorService._gmail_api_error(
        httpx.HTTPStatusError("forbidden", request=request, response=response), operation="查询邮件"
    )

    assert "未启用 Gmail API" in str(error)


@pytest.mark.asyncio
async def test_list_messages_reads_metadata_without_returning_the_access_token() -> None:
    service = GmailConnectorService(None)
    service._oauth = FakeOAuthService()
    requests: list[tuple[str, object]] = []

    async def request(_access_token: str, path: str, params):
        requests.append((path, params))
        if path == "/messages":
            return {"messages": [{"id": "message-1"}], "nextPageToken": "next-page", "resultSizeEstimate": 1}
        return {
            "id": "message-1",
            "threadId": "thread-1",
            "snippet": "邮件摘要",
            "labelIds": ["INBOX"],
            "payload": {
                "headers": [
                    {"name": "From", "value": "sender@example.com"},
                    {"name": "Subject", "value": "测试主题"},
                    {"name": "Date", "value": "Tue, 30 Jul 2026 10:00:00 +0800"},
                ]
            },
        }

    service._request_json = request
    result = await service.list_messages(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="connection-a",
        query="is:unread",
        max_results=10,
    )

    assert service._oauth.calls == [
        {"workspace_id": "workspace-a", "user_id": "user-a", "connection_id": "connection-a"}
    ]
    assert requests[0] == ("/messages", {"maxResults": 10, "q": "is:unread"})
    assert result == {
        "messages": [
            {
                "id": "message-1",
                "threadId": "thread-1",
                "from": "sender@example.com",
                "to": "",
                "subject": "测试主题",
                "date": "Tue, 30 Jul 2026 10:00:00 +0800",
                "snippet": "邮件摘要",
                "labelIds": ["INBOX"],
            }
        ],
        "nextPageToken": "next-page",
        "resultSizeEstimate": 1,
    }
    assert "access-token-kept-server-side" not in str(result)


def test_message_summary_normalizes_requested_headers() -> None:
    summary = GmailConnectorService._message_summary(
        {
            "id": "message-1",
            "threadId": "thread-1",
            "payload": {"headers": [{"name": "SUBJECT", "value": "主题"}]},
        }
    )

    assert summary["subject"] == "主题"
    assert summary["from"] == ""


def test_message_response_schema_accepts_gmail_wire_field_aliases() -> None:
    response = GmailMessageListResponse.model_validate(
        {
            "messages": [{"id": "message-1", "threadId": "thread-1", "from": "sender@example.com"}],
            "resultSizeEstimate": 1,
        }
    )

    assert response.messages[0].from_ == "sender@example.com"


@pytest.mark.asyncio
async def test_get_message_returns_bounded_plain_text_without_mime_or_token() -> None:
    service = GmailConnectorService(None)
    service._oauth = FakeOAuthService()
    encoded_body = urlsafe_b64encode("你好，正文内容".encode("utf-8")).decode("ascii").rstrip("=")

    async def request(_access_token: str, path: str, params):
        assert path == "/messages/message-1"
        assert params == {"format": "full"}
        return {
            "id": "message-1",
            "threadId": "thread-1",
            "snippet": "邮件摘要",
            "payload": {
                "headers": [{"name": "Subject", "value": "测试主题"}],
                "parts": [
                    {"mimeType": "text/html", "body": {"data": "PGI-aHRtbDwvYj4"}},
                    {"mimeType": "text/plain", "body": {"data": encoded_body}},
                ],
            },
        }

    service._request_json = request
    result = await service.get_message(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="connection-a",
        message_id="message-1",
    )

    assert result["bodyText"] == "你好，正文内容"
    assert result["bodyTruncated"] is False
    assert "access-token-kept-server-side" not in str(result)


@pytest.mark.asyncio
async def test_create_draft_builds_rfc_message_and_requires_compose_scope() -> None:
    service = GmailConnectorService(None)
    service._oauth = FakeOAuthService()
    requests: list[tuple[str, dict]] = []

    async def post(_access_token: str, path: str, json_body: dict):
        requests.append((path, json_body))
        return {
            "id": "draft-a",
            "message": {"id": "message-a", "threadId": "thread-a"},
        }

    service._post_json = post
    result = await service.create_draft(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="connection-a",
        to=["alice@example.com"],
        cc=["copy@example.com"],
        bcc=[],
        subject="项目进展",
        body_text="已完成。",
    )

    padding = "=" * (-len(requests[0][1]["message"]["raw"]) % 4)
    raw_message = urlsafe_b64decode(f"{requests[0][1]['message']['raw']}{padding}")
    message = BytesParser(policy=policy.default).parsebytes(raw_message)

    assert service._oauth.calls[-1]["required_scopes"] == (GMAIL_COMPOSE_SCOPE,)
    assert requests[0][0] == "/drafts"
    assert message["To"] == "alice@example.com"
    assert message["Cc"] == "copy@example.com"
    assert message["Subject"] == "项目进展"
    assert message.get_content().strip() == "已完成。"
    assert result == {
        "draftId": "draft-a",
        "messageId": "message-a",
        "threadId": "thread-a",
    }


@pytest.mark.asyncio
async def test_send_message_requires_send_scope_and_returns_safe_ids() -> None:
    service = GmailConnectorService(None)
    service._oauth = FakeOAuthService()
    requests: list[tuple[str, dict]] = []

    async def post(_access_token: str, path: str, json_body: dict):
        requests.append((path, json_body))
        return {"id": "message-a", "threadId": "thread-a", "labelIds": ["SENT"]}

    service._post_json = post
    result = await service.send_message(
        workspace_id="workspace-a",
        user_id="user-a",
        connection_id="connection-a",
        to=["alice@example.com"],
        subject="项目进展",
        body_text="已完成。",
    )

    assert service._oauth.calls[-1]["required_scopes"] == (GMAIL_SEND_SCOPE,)
    assert requests[0][0] == "/messages/send"
    assert result == {
        "messageId": "message-a",
        "threadId": "thread-a",
        "labelIds": ["SENT"],
    }
    assert "access-token-kept-server-side" not in str(result)


@pytest.mark.parametrize(
    ("recipients", "subject"),
    [
        ([], "主题"),
        (["alice@example.com\r\nBcc: attacker@example.com"], "主题"),
        (["not-an-email"], "主题"),
        (["alice@example.com"], "主题\r\nBcc: attacker@example.com"),
    ],
)
def test_raw_message_rejects_missing_or_header_injection_values(
    recipients: list[str],
    subject: str,
) -> None:
    with pytest.raises(ValueError):
        GmailConnectorService._build_raw_message(
            to=recipients,
            cc=[],
            bcc=[],
            subject=subject,
            body_text="正文",
        )
