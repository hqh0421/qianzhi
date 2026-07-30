"""DingTalk server-side adapter backed by a workspace application connection."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from urllib.parse import quote

import httpx

from app.services.integration_workspace_connection_service import IntegrationWorkspaceConnectionService

DINGTALK_API_BASE_URL = "https://api.dingtalk.com"


class DingTalkConnectorService:
    def __init__(self, session):
        self._connections = IntegrationWorkspaceConnectionService(session)

    async def send_group_message(
        self,
        *,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
        robot_code: str,
        open_conversation_id: str,
        title: str,
        text: str,
    ) -> dict:
        if "@all" in text.casefold() or "@所有人" in text:
            raise ValueError("P0 不允许通过钉钉连接器 @所有人")
        access_token = await self._access_token(workspace_id, actor_user_id, connection_id)
        payload = await self._request_json(
            access_token=access_token,
            method="POST",
            path="/v1.0/robot/groupMessages/send",
            json_body={
                "robotCode": robot_code.strip(),
                "openConversationId": open_conversation_id.strip(),
                "msgKey": "sampleMarkdown",
                "msgParam": json.dumps(
                    {"title": title.strip(), "text": text},
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            },
        )
        return {"processQueryKey": str(payload.get("processQueryKey") or "")}

    async def create_todo(
        self,
        *,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
        union_id: str,
        subject: str,
        executor_ids: list[str],
        source_id: str,
        description: str = "",
        due_at: datetime | None = None,
        priority: int = 20,
    ) -> dict:
        access_token = await self._access_token(workspace_id, actor_user_id, connection_id)
        body: dict[str, object] = {
            "subject": subject.strip(),
            "creatorId": union_id.strip(),
            "executorIds": [item.strip() for item in executor_ids if item.strip()],
            "sourceId": source_id.strip(),
            "priority": priority,
        }
        if description.strip():
            body["description"] = description.strip()
        if due_at is not None:
            if due_at.tzinfo is None:
                due_at = due_at.replace(tzinfo=UTC)
            body["dueTime"] = int(due_at.timestamp() * 1000)
        payload = await self._request_json(
            access_token=access_token,
            method="POST",
            path=f"/v1.0/todo/users/{quote(union_id, safe='')}/tasks",
            params={"operatorId": union_id.strip()},
            json_body=body,
        )
        return {
            "taskId": str(payload.get("id") or payload.get("taskId") or ""),
            "subject": str(payload.get("subject") or subject),
            "sourceId": str(payload.get("sourceId") or source_id),
            "createdTime": payload.get("createdTime"),
        }

    async def _access_token(self, workspace_id: str, actor_user_id: str, connection_id: str) -> str:
        _, access_token = await self._connections.get_access_token(
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            connection_id=connection_id,
            provider="dingtalk",
        )
        return access_token

    async def _request_json(
        self,
        *,
        access_token: str,
        method: str,
        path: str,
        params: dict | None = None,
        json_body: dict | None = None,
    ) -> dict:
        try:
            async with httpx.AsyncClient(timeout=20, trust_env=False) as client:
                response = await client.request(
                    method,
                    f"{DINGTALK_API_BASE_URL}{path}",
                    params=params,
                    json=json_body,
                    headers={
                        "x-acs-dingtalk-access-token": access_token,
                        "Content-Type": "application/json",
                    },
                )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ValueError("钉钉接口调用失败，请检查应用权限、目标标识或稍后重试") from exc
        if not isinstance(payload, dict):
            raise ValueError("钉钉接口响应无效")
        error_code = payload.get("code")
        if error_code not in (None, "", 0, "0", "ok"):
            raise ValueError("钉钉接口拒绝请求，请检查应用权限与目标范围")
        return payload
