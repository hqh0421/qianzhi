"""Google Calendar adapter backed by a personal IntegrationConnection."""

from __future__ import annotations

import hashlib
import logging
from base64 import b32hexencode
from email.utils import parseaddr
from urllib.parse import quote

import httpx

from app.config import settings
from app.services.integration_oauth_service import (
    GOOGLE_CALENDAR_EVENTS_SCOPE,
    GOOGLE_CALENDAR_READONLY_SCOPE,
    IntegrationOAuthService,
)

GOOGLE_CALENDAR_API_BASE_URL = "https://www.googleapis.com/calendar/v3"
logger = logging.getLogger(__name__)


class GoogleCalendarApiRequestError(ValueError):
    """Calendar API failure with a safe remediation message."""


class GoogleCalendarConnectorService:
    """Keep Calendar HTTP, validation, and response shaping out of dynamic tools."""

    def __init__(self, session):
        self._oauth = IntegrationOAuthService(session)

    async def list_events(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        calendar_id: str = "primary",
        time_min: str = "",
        time_max: str = "",
        query: str = "",
        max_results: int = 20,
        page_token: str = "",
    ) -> dict:
        _, access_token = await self._oauth.get_google_calendar_access_token(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
            required_scopes=(GOOGLE_CALENDAR_READONLY_SCOPE,),
        )
        payload = await self._request_json(
            access_token,
            f"/calendars/{quote(calendar_id, safe='')}/events",
            {
                "singleEvents": "true",
                "orderBy": "startTime",
                "maxResults": max_results,
                **({"timeMin": time_min} if time_min else {}),
                **({"timeMax": time_max} if time_max else {}),
                **({"q": query} if query else {}),
                **({"pageToken": page_token} if page_token else {}),
            },
        )
        items = payload.get("items") if isinstance(payload.get("items"), list) else []
        return {
            "events": [self._event_summary(item) for item in items if isinstance(item, dict)],
            "nextPageToken": str(payload.get("nextPageToken") or "") or None,
            "timeZone": str(payload.get("timeZone") or ""),
        }

    async def find_free_time(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        calendar_ids: list[str],
        time_min: str,
        time_max: str,
        time_zone: str = "UTC",
    ) -> dict:
        _, access_token = await self._oauth.get_google_calendar_access_token(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
            required_scopes=(GOOGLE_CALENDAR_READONLY_SCOPE,),
        )
        normalized_ids = self._normalize_calendar_ids(calendar_ids)
        payload = await self._send_json(
            "POST",
            access_token,
            "/freeBusy",
            {
                "timeMin": time_min,
                "timeMax": time_max,
                "timeZone": time_zone,
                "items": [{"id": item} for item in normalized_ids],
            },
        )
        calendars = payload.get("calendars") if isinstance(payload.get("calendars"), dict) else {}
        return {
            "timeMin": str(payload.get("timeMin") or time_min),
            "timeMax": str(payload.get("timeMax") or time_max),
            "calendars": {
                calendar_id: {
                    "busy": [
                        {"start": str(period.get("start") or ""), "end": str(period.get("end") or "")}
                        for period in details.get("busy", [])
                        if isinstance(period, dict)
                    ],
                    "errorCount": len(details.get("errors", [])) if isinstance(details.get("errors"), list) else 0,
                }
                for calendar_id, details in calendars.items()
                if isinstance(details, dict)
            },
        }

    async def create_event(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        calendar_id: str,
        summary: str,
        start_date_time: str,
        end_date_time: str,
        time_zone: str,
        idempotency_key: str,
        description: str = "",
        attendees: list[str] | None = None,
    ) -> dict:
        _, access_token = await self._oauth.get_google_calendar_access_token(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
            required_scopes=(GOOGLE_CALENDAR_EVENTS_SCOPE,),
        )
        body = {
            "id": self._event_id(idempotency_key),
            "summary": summary,
            "description": description,
            "start": {"dateTime": start_date_time, "timeZone": time_zone},
            "end": {"dateTime": end_date_time, "timeZone": time_zone},
            "attendees": [{"email": email} for email in self._normalize_attendees(attendees or [])],
        }
        payload = await self._send_json(
            "POST",
            access_token,
            f"/calendars/{quote(calendar_id, safe='')}/events",
            body,
        )
        return self._event_summary(payload)

    async def update_event(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        calendar_id: str,
        event_id: str,
        summary: str | None = None,
        start_date_time: str | None = None,
        end_date_time: str | None = None,
        time_zone: str | None = None,
        description: str | None = None,
        attendees: list[str] | None = None,
    ) -> dict:
        _, access_token = await self._oauth.get_google_calendar_access_token(
            workspace_id=workspace_id,
            user_id=user_id,
            connection_id=connection_id,
            required_scopes=(GOOGLE_CALENDAR_EVENTS_SCOPE,),
        )
        if (start_date_time is None) != (end_date_time is None):
            raise ValueError("Google 日历更新开始和结束时间必须同时提供")
        body: dict[str, object] = {}
        if summary is not None:
            body["summary"] = summary
        if description is not None:
            body["description"] = description
        if start_date_time is not None and end_date_time is not None:
            zone = time_zone or "UTC"
            body["start"] = {"dateTime": start_date_time, "timeZone": zone}
            body["end"] = {"dateTime": end_date_time, "timeZone": zone}
        if attendees is not None:
            body["attendees"] = [{"email": email} for email in self._normalize_attendees(attendees)]
        if not body:
            raise ValueError("Google 日历更新至少需要一个变更字段")
        payload = await self._send_json(
            "PATCH",
            access_token,
            f"/calendars/{quote(calendar_id, safe='')}/events/{quote(event_id, safe='')}",
            body,
        )
        return self._event_summary(payload)

    async def _request_json(self, access_token: str, path: str, params: dict) -> dict:
        try:
            async with httpx.AsyncClient(
                timeout=15,
                trust_env=False,
                proxy=settings.integration_oauth_proxy_url or None,
            ) as client:
                response = await client.get(
                    f"{GOOGLE_CALENDAR_API_BASE_URL}{path}",
                    params=params,
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise self._calendar_api_error(exc, operation="读取") from exc
        except httpx.HTTPError as exc:
            raise GoogleCalendarApiRequestError("无法连接 Google 日历服务，请检查代理后重试") from exc
        except ValueError as exc:
            raise GoogleCalendarApiRequestError("Google 日历响应无效，请稍后重试") from exc
        if not isinstance(payload, dict):
            raise GoogleCalendarApiRequestError("Google 日历响应无效")
        return payload

    async def _send_json(
        self,
        method: str,
        access_token: str,
        path: str,
        json_body: dict,
    ) -> dict:
        try:
            async with httpx.AsyncClient(
                timeout=15,
                trust_env=False,
                proxy=settings.integration_oauth_proxy_url or None,
            ) as client:
                response = await client.request(
                    method,
                    f"{GOOGLE_CALENDAR_API_BASE_URL}{path}",
                    json=json_body,
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise self._calendar_api_error(exc, operation="写入") from exc
        except httpx.HTTPError as exc:
            raise GoogleCalendarApiRequestError("无法连接 Google 日历服务，请检查代理后重试") from exc
        except ValueError as exc:
            raise GoogleCalendarApiRequestError("Google 日历写入响应无效，请稍后重试") from exc
        if not isinstance(payload, dict):
            raise GoogleCalendarApiRequestError("Google 日历写入响应无效")
        return payload

    @staticmethod
    def _calendar_api_error(exc: httpx.HTTPStatusError, *, operation: str) -> GoogleCalendarApiRequestError:
        status = exc.response.status_code
        reason_values: list[str] = []
        try:
            payload = exc.response.json()
            error = payload.get("error") if isinstance(payload, dict) else None
            if isinstance(error, dict):
                reason_values.extend(
                    str(item.get("reason") or "") for item in error.get("errors", []) if isinstance(item, dict)
                )
                reason_values.extend(
                    str(item.get("reason") or item.get("metadata", {}).get("service") or "")
                    for item in error.get("details", [])
                    if isinstance(item, dict)
                )
                reason_values.append(str(error.get("status") or ""))
        except ValueError:
            pass
        reasons = " ".join(reason_values).casefold()
        if status == 401:
            return GoogleCalendarApiRequestError("Google 日历访问令牌已失效或被撤销，请重新授权")
        if status == 403 and ("service_disabled" in reasons or "accessnotconfigured" in reasons):
            return GoogleCalendarApiRequestError("当前 Google Cloud 项目未启用 Calendar API")
        if status == 403 and ("insufficient" in reasons or "access_denied" in reasons):
            return GoogleCalendarApiRequestError("Google 日历授权范围不足，请重新授权")
        if status == 403:
            return GoogleCalendarApiRequestError("Google Calendar API 拒绝访问，请检查 API、Scope 和域策略")
        if status == 404:
            return GoogleCalendarApiRequestError("Google 日历或事件不存在，或当前账号无权访问")
        if status == 409:
            return GoogleCalendarApiRequestError("该幂等键对应的日程已存在，请查询现有事件后继续")
        if status == 429:
            return GoogleCalendarApiRequestError("Google Calendar API 请求过于频繁，请稍后重试")
        return GoogleCalendarApiRequestError(f"Google Calendar API {operation}失败（HTTP {status}）")

    @staticmethod
    def _normalize_calendar_ids(calendar_ids: list[str]) -> list[str]:
        normalized = [str(item).strip() for item in calendar_ids if str(item).strip()]
        if not normalized:
            raise ValueError("至少需要一个 Google 日历 ID")
        if len(normalized) > 20:
            raise ValueError("单次最多查询 20 个 Google 日历")
        return list(dict.fromkeys(normalized))

    @staticmethod
    def _normalize_attendees(attendees: list[str]) -> list[str]:
        normalized: list[str] = []
        for raw_value in attendees:
            value = str(raw_value).strip()
            _, address = parseaddr(value)
            if not address or "@" not in address or address.startswith("@") or address.endswith("@"):
                raise ValueError("参与人邮箱地址无效")
            normalized.append(address.casefold())
        return list(dict.fromkeys(normalized))

    @staticmethod
    def _event_id(idempotency_key: str) -> str:
        normalized = idempotency_key.strip()
        if len(normalized) < 8:
            raise ValueError("Google 日历写入幂等键至少需要 8 个字符")
        digest = hashlib.sha256(normalized.encode("utf-8")).digest()[:16]
        return b32hexencode(digest).decode("ascii").rstrip("=").casefold()

    @staticmethod
    def _event_summary(event: dict) -> dict:
        start = event.get("start") if isinstance(event.get("start"), dict) else {}
        end = event.get("end") if isinstance(event.get("end"), dict) else {}
        attendees = event.get("attendees") if isinstance(event.get("attendees"), list) else []
        return {
            "id": str(event.get("id") or ""),
            "status": str(event.get("status") or ""),
            "summary": str(event.get("summary") or ""),
            "description": str(event.get("description") or "")[:2000],
            "start": str(start.get("dateTime") or start.get("date") or ""),
            "end": str(end.get("dateTime") or end.get("date") or ""),
            "timeZone": str(start.get("timeZone") or end.get("timeZone") or ""),
            "htmlLink": str(event.get("htmlLink") or ""),
            "organizer": str(
                (event.get("organizer") or {}).get("email") if isinstance(event.get("organizer"), dict) else ""
            ),
            "attendees": [
                {
                    "email": str(item.get("email") or ""),
                    "responseStatus": str(item.get("responseStatus") or ""),
                }
                for item in attendees
                if isinstance(item, dict)
            ],
        }
