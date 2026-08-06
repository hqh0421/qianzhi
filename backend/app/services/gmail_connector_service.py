"""Gmail adapter backed by a personal IntegrationConnection."""

from __future__ import annotations

import logging
from base64 import urlsafe_b64decode, urlsafe_b64encode
from email.message import EmailMessage
from email.utils import parseaddr
from urllib.parse import quote

import httpx

from app.config import settings
from app.services.integration_oauth_service import (
    GMAIL_COMPOSE_SCOPE,
    GMAIL_SEND_SCOPE,
    IntegrationOAuthService,
)

GMAIL_API_BASE_URL = "https://gmail.googleapis.com/gmail/v1/users/me"
METADATA_HEADERS = ("From", "To", "Subject", "Date")
MESSAGE_BODY_MAX_CHARS = 20_000
logger = logging.getLogger(__name__)


class GmailApiRequestError(ValueError):
    """Gmail API failure with a safe remediation message."""


class GmailConnectorService:
    """Keep Gmail HTTP and message parsing out of generic dynamic tools."""

    def __init__(self, session):
        self._oauth = IntegrationOAuthService(session)

    async def list_messages(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        query: str = "",
        max_results: int = 10,
        page_token: str = "",
    ) -> dict:
        _, access_token = await self._oauth.get_gmail_access_token(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
        )
        list_payload = await self._request_json(
            access_token,
            "/messages",
            {
                "maxResults": max_results,
                **({"q": query} if query else {}),
                **({"pageToken": page_token} if page_token else {}),
            },
        )
        message_refs = list_payload.get("messages") if isinstance(list_payload.get("messages"), list) else []
        messages: list[dict] = []
        for message_ref in message_refs[:max_results]:
            message_id = str(message_ref.get("id") or "") if isinstance(message_ref, dict) else ""
            if not message_id:
                continue
            detail = await self._request_json(
                access_token,
                f"/messages/{quote(message_id, safe='')}",
                [("format", "metadata"), *(("metadataHeaders", header) for header in METADATA_HEADERS)],
            )
            messages.append(self._message_summary(detail))
        return {
            "messages": messages,
            "nextPageToken": str(list_payload.get("nextPageToken") or "") or None,
            "resultSizeEstimate": int(list_payload.get("resultSizeEstimate") or 0),
        }

    async def get_message(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        message_id: str,
    ) -> dict:
        _, access_token = await self._oauth.get_gmail_access_token(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
        )
        payload = await self._request_json(
            access_token,
            f"/messages/{quote(message_id, safe='')}",
            {"format": "full"},
        )
        return self._message_detail(payload)

    async def create_draft(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        to: list[str],
        subject: str,
        body_text: str,
        cc: list[str] | None = None,
        bcc: list[str] | None = None,
    ) -> dict:
        _, access_token = await self._oauth.get_gmail_access_token(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
            required_scopes=(GMAIL_COMPOSE_SCOPE,),
        )
        raw = self._build_raw_message(to=to, cc=cc or [], bcc=bcc or [], subject=subject, body_text=body_text)
        payload = await self._post_json(access_token, "/drafts", {"message": {"raw": raw}})
        message = payload.get("message") if isinstance(payload.get("message"), dict) else {}
        return {
            "draftId": str(payload.get("id") or ""),
            "messageId": str(message.get("id") or ""),
            "threadId": str(message.get("threadId") or ""),
        }

    async def send_message(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        to: list[str],
        subject: str,
        body_text: str,
        cc: list[str] | None = None,
        bcc: list[str] | None = None,
    ) -> dict:
        _, access_token = await self._oauth.get_gmail_access_token(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
            required_scopes=(GMAIL_SEND_SCOPE,),
        )
        raw = self._build_raw_message(to=to, cc=cc or [], bcc=bcc or [], subject=subject, body_text=body_text)
        payload = await self._post_json(access_token, "/messages/send", {"raw": raw})
        return {
            "messageId": str(payload.get("id") or ""),
            "threadId": str(payload.get("threadId") or ""),
            "labelIds": [str(item) for item in payload.get("labelIds", []) if isinstance(item, str)],
        }

    async def _request_json(self, access_token: str, path: str, params: dict | list[tuple[str, str]]) -> dict:
        try:
            async with httpx.AsyncClient(
                timeout=15,
                trust_env=False,
                proxy=settings.integration_oauth_proxy_url or None,
            ) as client:
                response = await client.get(
                    f"{GMAIL_API_BASE_URL}{path}",
                    params=params,
                    headers={"Authorization": f"Bearer {access_token}"},
                )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise self._gmail_api_error(exc, operation="查询邮件") from exc
        except httpx.HTTPError as exc:
            logger.warning("Gmail API request failed: type=%s", type(exc).__name__)
            raise GmailApiRequestError("无法连接 Gmail 服务，请检查代理后重试") from exc
        except ValueError as exc:
            raise GmailApiRequestError("Gmail 邮件响应无效，请稍后重试") from exc
        if not isinstance(payload, dict):
            raise ValueError("Gmail 邮件响应无效")
        return payload

    async def _post_json(self, access_token: str, path: str, json_body: dict) -> dict:
        try:
            async with httpx.AsyncClient(
                timeout=20,
                trust_env=False,
                proxy=settings.integration_oauth_proxy_url or None,
            ) as client:
                response = await client.post(
                    f"{GMAIL_API_BASE_URL}{path}",
                    json=json_body,
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Content-Type": "application/json",
                    },
                )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise self._gmail_api_error(exc, operation="写入邮件") from exc
        except httpx.HTTPError as exc:
            logger.warning("Gmail API request failed: type=%s", type(exc).__name__)
            raise GmailApiRequestError("无法连接 Gmail 服务，请检查代理后重试") from exc
        except ValueError as exc:
            raise GmailApiRequestError("Gmail 写入响应无效，请稍后重试") from exc
        if not isinstance(payload, dict):
            raise ValueError("Gmail 写入响应无效")
        return payload

    @staticmethod
    def _gmail_api_error(exc: httpx.HTTPStatusError, *, operation: str) -> GmailApiRequestError:
        response = exc.response
        provider_status = ""
        provider_reasons: set[str] = set()
        try:
            payload = response.json()
            error = payload.get("error") if isinstance(payload, dict) else None
            if isinstance(error, dict):
                provider_status = str(error.get("status") or "").upper()
                for items_key in ("errors", "details"):
                    items = error.get(items_key)
                    if isinstance(items, list):
                        provider_reasons.update(
                            str(item.get("reason") or "").upper()
                            for item in items
                            if isinstance(item, dict) and item.get("reason")
                        )
        except (TypeError, ValueError):
            pass
        logger.warning(
            "Gmail API %s rejected: status=%s provider_status=%s provider_reasons=%s",
            operation,
            response.status_code,
            provider_status or "unknown",
            ",".join(sorted(provider_reasons)) or "unknown",
        )
        if response.status_code == 401:
            return GmailApiRequestError("Gmail 访问令牌已失效或被撤销，请重新授权")
        if response.status_code == 403 and provider_reasons & {"ACCESSNOTCONFIGURED", "SERVICE_DISABLED"}:
            return GmailApiRequestError("当前 Google Cloud 项目未启用 Gmail API，请在 API 库启用 Gmail API 后重试")
        if response.status_code == 403 and provider_status == "ACCESS_TOKEN_SCOPE_INSUFFICIENT":
            return GmailApiRequestError("Gmail 授权范围不足，请确认已授予 gmail.readonly 后重新授权")
        if response.status_code == 403 and "DOMAINPOLICY" in provider_reasons:
            return GmailApiRequestError("Google Workspace 域策略禁止该应用访问 Gmail，请联系域管理员放行")
        if response.status_code == 403:
            return GmailApiRequestError("Gmail API 拒绝访问，请确认 Google Cloud 已启用 Gmail API 并检查授权范围")
        if response.status_code == 429:
            return GmailApiRequestError("Gmail API 请求过于频繁，请稍后重试")
        return GmailApiRequestError(f"Gmail {operation}被服务端拒绝（HTTP {response.status_code}），请稍后重试或重新授权")

    @staticmethod
    def _build_raw_message(
        *,
        to: list[str],
        cc: list[str],
        bcc: list[str],
        subject: str,
        body_text: str,
    ) -> str:
        recipients = GmailConnectorService._normalize_recipients(to, required=True)
        cc_recipients = GmailConnectorService._normalize_recipients(cc)
        bcc_recipients = GmailConnectorService._normalize_recipients(bcc)
        if "\r" in subject or "\n" in subject:
            raise ValueError("Gmail 邮件主题不能包含换行")
        message = EmailMessage()
        message["To"] = ", ".join(recipients)
        if cc_recipients:
            message["Cc"] = ", ".join(cc_recipients)
        if bcc_recipients:
            message["Bcc"] = ", ".join(bcc_recipients)
        message["Subject"] = subject
        message.set_content(body_text)
        return urlsafe_b64encode(message.as_bytes()).decode("ascii").rstrip("=")

    @staticmethod
    def _normalize_recipients(values: list[str], *, required: bool = False) -> list[str]:
        normalized: list[str] = []
        for value in values:
            candidate = value.strip()
            if not candidate or "\r" in candidate or "\n" in candidate:
                raise ValueError("Gmail 收件人地址无效")
            _, address = parseaddr(candidate)
            if address != candidate or "@" not in address or address.startswith("@") or address.endswith("@"):
                raise ValueError("Gmail 收件人地址无效")
            normalized.append(address)
        if required and not normalized:
            raise ValueError("Gmail 至少需要一个收件人")
        return normalized

    @staticmethod
    def _message_summary(payload: dict) -> dict:
        by_name = GmailConnectorService._headers_by_name(payload)
        return {
            "id": str(payload.get("id") or ""),
            "threadId": str(payload.get("threadId") or ""),
            "from": by_name.get("from", ""),
            "to": by_name.get("to", ""),
            "subject": by_name.get("subject", ""),
            "date": by_name.get("date", ""),
            "snippet": str(payload.get("snippet") or ""),
            "labelIds": [str(item) for item in payload.get("labelIds", []) if isinstance(item, str)],
        }

    @staticmethod
    def _message_detail(payload: dict) -> dict:
        summary = GmailConnectorService._message_summary(payload)
        body, truncated = GmailConnectorService._plain_text_body(payload.get("payload"))
        return {**summary, "bodyText": body, "bodyTruncated": truncated}

    @staticmethod
    def _headers_by_name(payload: dict) -> dict[str, str]:
        headers = payload.get("payload", {}).get("headers", []) if isinstance(payload.get("payload"), dict) else []
        by_name = {
            str(item.get("name") or "").casefold(): str(item.get("value") or "")
            for item in headers
            if isinstance(item, dict)
        }
        return by_name

    @staticmethod
    def _plain_text_body(payload: object) -> tuple[str, bool]:
        def visit(part: object) -> str:
            if not isinstance(part, dict):
                return ""
            mime_type = str(part.get("mimeType") or "").casefold()
            body = part.get("body")
            data = body.get("data") if isinstance(body, dict) else ""
            if mime_type == "text/plain" and isinstance(data, str) and data:
                try:
                    padding = "=" * (-len(data) % 4)
                    return urlsafe_b64decode(f"{data}{padding}").decode("utf-8", errors="replace")
                except (ValueError, UnicodeDecodeError):
                    return ""
            for child in part.get("parts") or []:
                text = visit(child)
                if text:
                    return text
            return ""

        text = visit(payload)
        return text[:MESSAGE_BODY_MAX_CHARS], len(text) > MESSAGE_BODY_MAX_CHARS
