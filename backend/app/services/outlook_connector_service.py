"""Microsoft Graph Outlook adapter backed by a personal IntegrationConnection."""

from __future__ import annotations

import logging
from email.utils import parseaddr
from urllib.parse import quote

import httpx

from app.config import settings
from app.services.integration_oauth_service import (
    OUTLOOK_MAIL_READ_SCOPE,
    OUTLOOK_MAIL_READWRITE_SCOPE,
    OUTLOOK_MAIL_SEND_SCOPE,
    IntegrationOAuthService,
)

MICROSOFT_GRAPH_API_BASE_URL = "https://graph.microsoft.com/v1.0"
MESSAGE_BODY_MAX_CHARS = 20_000
logger = logging.getLogger(__name__)


class OutlookGraphRequestError(ValueError):
    """Microsoft Graph failure with a safe remediation message."""

    def __init__(self, message: str, *, outcome_uncertain: bool = False):
        super().__init__(message)
        self.outcome_uncertain = outcome_uncertain


class OutlookConnectorService:
    """Keep Graph HTTP, recipient validation, and response shaping out of dynamic tools."""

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
        _, access_token = await self._oauth.get_outlook_access_token(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
            required_scopes=(OUTLOOK_MAIL_READ_SCOPE,),
        )
        skip = self._page_offset(page_token)
        params: dict[str, object] = {
            "$top": max_results,
            "$skip": skip,
            "$select": (
                "id,conversationId,subject,from,toRecipients,receivedDateTime,"
                "sentDateTime,bodyPreview,isRead,hasAttachments,webLink"
            ),
        }
        normalized_query = query.strip()
        if normalized_query:
            params["$search"] = f'"{self._escape_search(normalized_query)}"'
        else:
            params["$orderby"] = "receivedDateTime desc"
        payload = await self._request_json(access_token, "/me/messages", params)
        items = payload.get("value") if isinstance(payload.get("value"), list) else []
        messages = [self._message_summary(item) for item in items if isinstance(item, dict)]
        return {
            "messages": messages,
            "nextPageToken": str(skip + len(messages)) if payload.get("@odata.nextLink") else None,
            "resultSizeEstimate": len(messages),
        }

    async def get_message(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        message_id: str,
    ) -> dict:
        _, access_token = await self._oauth.get_outlook_access_token(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
            required_scopes=(OUTLOOK_MAIL_READ_SCOPE,),
        )
        payload = await self._request_json(
            access_token,
            f"/me/messages/{quote(message_id, safe='')}",
            {
                "$select": (
                    "id,conversationId,subject,from,toRecipients,ccRecipients,bccRecipients,"
                    "receivedDateTime,sentDateTime,body,bodyPreview,isRead,hasAttachments,webLink"
                )
            },
            headers={"Prefer": 'outlook.body-content-type="text"'},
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
        _, access_token = await self._oauth.get_outlook_access_token(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
            required_scopes=(OUTLOOK_MAIL_READWRITE_SCOPE,),
        )
        payload = await self._send_json(
            "POST",
            access_token,
            "/me/messages",
            self._message_payload(to=to, cc=cc or [], bcc=bcc or [], subject=subject, body_text=body_text),
        )
        return {
            "draftId": str(payload.get("id") or ""),
            "conversationId": str(payload.get("conversationId") or ""),
            "webLink": str(payload.get("webLink") or ""),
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
        _, access_token = await self._oauth.get_outlook_access_token(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
            required_scopes=(OUTLOOK_MAIL_SEND_SCOPE,),
        )
        await self._send_json(
            "POST",
            access_token,
            "/me/sendMail",
            {
                "message": self._message_payload(
                    to=to,
                    cc=cc or [],
                    bcc=bcc or [],
                    subject=subject,
                    body_text=body_text,
                ),
                "saveToSentItems": True,
            },
            allow_empty=True,
        )
        return {"accepted": True, "savedToSentItems": True}

    async def _request_json(
        self,
        access_token: str,
        path: str,
        params: dict[str, object],
        *,
        headers: dict[str, str] | None = None,
    ) -> dict:
        try:
            async with httpx.AsyncClient(
                timeout=15,
                trust_env=False,
                proxy=settings.integration_oauth_proxy_url or None,
            ) as client:
                response = await client.get(
                    f"{MICROSOFT_GRAPH_API_BASE_URL}{path}",
                    params=params,
                    headers={"Authorization": f"Bearer {access_token}", **(headers or {})},
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise self._graph_error(exc, operation="读取邮件") from exc
        except httpx.HTTPError as exc:
            logger.warning("Microsoft Graph request failed: type=%s", type(exc).__name__)
            raise OutlookGraphRequestError("无法连接 Microsoft Graph，请检查网络或代理后重试") from exc
        except ValueError as exc:
            raise OutlookGraphRequestError("Microsoft Graph 邮件响应无效，请稍后重试") from exc
        if not isinstance(payload, dict):
            raise OutlookGraphRequestError("Microsoft Graph 邮件响应无效")
        return payload

    async def _send_json(
        self,
        method: str,
        access_token: str,
        path: str,
        json_body: dict,
        *,
        allow_empty: bool = False,
    ) -> dict:
        try:
            async with httpx.AsyncClient(
                timeout=20,
                trust_env=False,
                proxy=settings.integration_oauth_proxy_url or None,
            ) as client:
                response = await client.request(
                    method,
                    f"{MICROSOFT_GRAPH_API_BASE_URL}{path}",
                    json=json_body,
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Content-Type": "application/json",
                    },
                )
                response.raise_for_status()
                if allow_empty and response.status_code in {202, 204}:
                    return {}
                payload = response.json()
        except httpx.HTTPStatusError as exc:
            error = self._graph_error(exc, operation="写入邮件")
            if self._write_outcome_uncertain(exc.response.status_code):
                error.outcome_uncertain = True
            raise error from exc
        except httpx.HTTPError as exc:
            logger.warning("Microsoft Graph write failed: type=%s", type(exc).__name__)
            raise OutlookGraphRequestError(
                "无法确认 Microsoft Graph 是否已完成写入；请先核对邮箱，勿直接重试",
                outcome_uncertain=True,
            ) from exc
        except ValueError as exc:
            raise OutlookGraphRequestError(
                "Microsoft Graph 写入响应无效，无法确认结果；请先核对邮箱，勿直接重试",
                outcome_uncertain=True,
            ) from exc
        if not isinstance(payload, dict):
            raise OutlookGraphRequestError("Microsoft Graph 写入响应无效")
        return payload

    @staticmethod
    def _write_outcome_uncertain(status: int) -> bool:
        return status == 408 or status >= 500

    @staticmethod
    def _graph_error(exc: httpx.HTTPStatusError, *, operation: str) -> OutlookGraphRequestError:
        status = exc.response.status_code
        error_code = ""
        try:
            payload = exc.response.json()
            error = payload.get("error") if isinstance(payload, dict) else None
            if isinstance(error, dict):
                error_code = str(error.get("code") or "").casefold()
        except ValueError:
            pass
        logger.warning(
            "Microsoft Graph %s rejected: status=%s code=%s",
            operation,
            status,
            error_code or "unknown",
        )
        if status == 401 or error_code in {"invalidauthenticationtoken", "invalidtoken"}:
            return OutlookGraphRequestError("Outlook 访问令牌已失效或被撤销，请重新授权")
        if status == 403 or error_code in {"erroraccessdenied", "authorization_requestdenied"}:
            return OutlookGraphRequestError("Outlook 授权范围不足或被组织策略阻止，请重新授权或联系管理员")
        if status == 404 or error_code in {"erroritemnotfound", "mailboxnotenabledforrestapi"}:
            return OutlookGraphRequestError("Outlook 邮件或邮箱不存在，或当前账号无权访问")
        if status == 429 or error_code in {"toomanyrequests", "errorserverbusy"}:
            return OutlookGraphRequestError("Microsoft Graph 请求过于频繁，请稍后重试")
        if status == 507 or error_code == "errorquotaexceeded":
            return OutlookGraphRequestError("Outlook 邮箱配额不足，无法完成写入")
        return OutlookGraphRequestError(f"Microsoft Graph {operation}失败（HTTP {status}）")

    @staticmethod
    def _message_payload(
        *,
        to: list[str],
        cc: list[str],
        bcc: list[str],
        subject: str,
        body_text: str,
    ) -> dict:
        if "\r" in subject or "\n" in subject:
            raise ValueError("Outlook 邮件主题不能包含换行")
        return {
            "subject": subject,
            "body": {"contentType": "Text", "content": body_text},
            "toRecipients": OutlookConnectorService._recipients(to, required=True),
            "ccRecipients": OutlookConnectorService._recipients(cc),
            "bccRecipients": OutlookConnectorService._recipients(bcc),
        }

    @staticmethod
    def _recipients(values: list[str], *, required: bool = False) -> list[dict]:
        normalized: list[str] = []
        for raw_value in values:
            value = str(raw_value).strip()
            _, address = parseaddr(value)
            if (
                not value
                or "\r" in value
                or "\n" in value
                or address != value
                or "@" not in address
                or address.startswith("@")
                or address.endswith("@")
            ):
                raise ValueError("Outlook 收件人地址无效")
            normalized.append(address.casefold())
        normalized = list(dict.fromkeys(normalized))
        if required and not normalized:
            raise ValueError("Outlook 至少需要一个收件人")
        return [{"emailAddress": {"address": address}} for address in normalized]

    @staticmethod
    def _message_summary(payload: dict) -> dict:
        return {
            "id": str(payload.get("id") or ""),
            "conversationId": str(payload.get("conversationId") or ""),
            "from": OutlookConnectorService._address(payload.get("from")),
            "to": OutlookConnectorService._addresses(payload.get("toRecipients")),
            "subject": str(payload.get("subject") or ""),
            "receivedDateTime": str(payload.get("receivedDateTime") or ""),
            "sentDateTime": str(payload.get("sentDateTime") or ""),
            "bodyPreview": str(payload.get("bodyPreview") or "")[:500],
            "isRead": bool(payload.get("isRead")),
            "hasAttachments": bool(payload.get("hasAttachments")),
            "webLink": str(payload.get("webLink") or ""),
        }

    @staticmethod
    def _message_detail(payload: dict) -> dict:
        summary = OutlookConnectorService._message_summary(payload)
        body = payload.get("body") if isinstance(payload.get("body"), dict) else {}
        body_text = str(body.get("content") or payload.get("bodyPreview") or "")
        return {
            **summary,
            "cc": OutlookConnectorService._addresses(payload.get("ccRecipients")),
            "bcc": OutlookConnectorService._addresses(payload.get("bccRecipients")),
            "bodyText": body_text[:MESSAGE_BODY_MAX_CHARS],
            "bodyTruncated": len(body_text) > MESSAGE_BODY_MAX_CHARS,
        }

    @staticmethod
    def _address(value: object) -> str:
        email_address = value.get("emailAddress") if isinstance(value, dict) else None
        if not isinstance(email_address, dict):
            return ""
        name = str(email_address.get("name") or "").strip()
        address = str(email_address.get("address") or "").strip()
        return f"{name} <{address}>" if name and address else address or name

    @staticmethod
    def _addresses(value: object) -> str:
        if not isinstance(value, list):
            return ""
        return ", ".join(
            address
            for address in (OutlookConnectorService._address(item) for item in value)
            if address
        )

    @staticmethod
    def _escape_search(value: str) -> str:
        return value.replace("\\", "\\\\").replace('"', '\\"')

    @staticmethod
    def _page_offset(page_token: str) -> int:
        normalized = page_token.strip()
        if not normalized:
            return 0
        if not normalized.isdigit():
            raise ValueError("Outlook 下一页标记无效")
        offset = int(normalized)
        if offset > 10_000:
            raise ValueError("Outlook 分页偏移过大，请缩小搜索范围")
        return offset
