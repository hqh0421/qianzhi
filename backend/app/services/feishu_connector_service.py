"""Feishu server-side adapter backed by a workspace application connection."""

from __future__ import annotations

import json
from urllib.parse import quote

import httpx

from app.services.integration_workspace_connection_service import IntegrationWorkspaceConnectionService

FEISHU_API_BASE_URL = "https://open.feishu.cn/open-apis"
FEISHU_DOCUMENT_MAX_CHARS = 20_000
FEISHU_RECEIVE_ID_TYPES = frozenset({"chat_id", "open_id", "user_id", "union_id", "email"})


class FeishuConnectorService:
    def __init__(self, session):
        self._connections = IntegrationWorkspaceConnectionService(session)

    async def send_message(
        self,
        *,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
        receive_id_type: str,
        receive_id: str,
        text: str,
    ) -> dict:
        normalized_type = receive_id_type.strip()
        if normalized_type not in FEISHU_RECEIVE_ID_TYPES:
            raise ValueError("飞书收件人类型无效")
        if '<at id="all">' in text.casefold():
            raise ValueError("P0 不允许通过飞书连接器 @所有人")
        access_token = await self._access_token(workspace_id, actor_user_id, connection_id)
        data = await self._request_json(
            access_token=access_token,
            method="POST",
            path="/im/v1/messages",
            params={"receive_id_type": normalized_type},
            json_body={
                "receive_id": receive_id.strip(),
                "msg_type": "text",
                "content": json.dumps({"text": text}, ensure_ascii=False, separators=(",", ":")),
            },
        )
        return {
            "messageId": str(data.get("message_id") or ""),
            "chatId": str(data.get("chat_id") or ""),
            "createTime": str(data.get("create_time") or ""),
        }

    async def list_bitable_records(
        self,
        *,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
        app_token: str,
        table_id: str,
        page_size: int = 20,
        page_token: str = "",
        filter_expression: str = "",
    ) -> dict:
        access_token = await self._access_token(workspace_id, actor_user_id, connection_id)
        data = await self._request_json(
            access_token=access_token,
            method="GET",
            path=self._records_path(app_token, table_id),
            params={
                "page_size": min(max(page_size, 1), 100),
                **({"page_token": page_token} if page_token else {}),
                **({"filter": filter_expression} if filter_expression else {}),
            },
        )
        items = data.get("items") if isinstance(data.get("items"), list) else []
        return {
            "records": [
                {
                    "recordId": str(item.get("record_id") or ""),
                    "fields": item.get("fields") if isinstance(item.get("fields"), dict) else {},
                }
                for item in items[:100]
                if isinstance(item, dict)
            ],
            "hasMore": bool(data.get("has_more")),
            "pageToken": str(data.get("page_token") or "") or None,
            "total": int(data.get("total") or 0),
        }

    async def create_bitable_record(
        self,
        *,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
        app_token: str,
        table_id: str,
        fields: dict,
        client_token: str,
    ) -> dict:
        access_token = await self._access_token(workspace_id, actor_user_id, connection_id)
        data = await self._request_json(
            access_token=access_token,
            method="POST",
            path=self._records_path(app_token, table_id),
            params={"client_token": client_token},
            json_body={"fields": fields},
        )
        record = data.get("record") if isinstance(data.get("record"), dict) else data
        return {
            "recordId": str(record.get("record_id") or ""),
            "fields": record.get("fields") if isinstance(record.get("fields"), dict) else fields,
        }

    async def update_bitable_record(
        self,
        *,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
        app_token: str,
        table_id: str,
        record_id: str,
        fields: dict,
        client_token: str,
    ) -> dict:
        access_token = await self._access_token(workspace_id, actor_user_id, connection_id)
        data = await self._request_json(
            access_token=access_token,
            method="PUT",
            path=f"{self._records_path(app_token, table_id)}/{quote(record_id, safe='')}",
            params={"client_token": client_token},
            json_body={"fields": fields},
        )
        record = data.get("record") if isinstance(data.get("record"), dict) else data
        return {
            "recordId": str(record.get("record_id") or record_id),
            "fields": record.get("fields") if isinstance(record.get("fields"), dict) else fields,
        }

    async def read_document(
        self,
        *,
        workspace_id: str,
        actor_user_id: str,
        connection_id: str,
        document_id: str,
    ) -> dict:
        access_token = await self._access_token(workspace_id, actor_user_id, connection_id)
        data = await self._request_json(
            access_token=access_token,
            method="GET",
            path=f"/docx/v1/documents/{quote(document_id, safe='')}/raw_content",
        )
        content = str(data.get("content") or "")
        return {
            "documentId": document_id,
            "content": content[:FEISHU_DOCUMENT_MAX_CHARS],
            "truncated": len(content) > FEISHU_DOCUMENT_MAX_CHARS,
            "sourceUrl": f"https://feishu.cn/docx/{quote(document_id, safe='')}",
        }

    async def _access_token(self, workspace_id: str, actor_user_id: str, connection_id: str) -> str:
        _, access_token = await self._connections.get_access_token(
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            connection_id=connection_id,
            provider="feishu",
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
                    f"{FEISHU_API_BASE_URL}{path}",
                    params=params,
                    json=json_body,
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Content-Type": "application/json; charset=utf-8",
                    },
                )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ValueError("飞书接口调用失败，请检查应用权限、资源授权或稍后重试") from exc
        if not isinstance(payload, dict):
            raise ValueError("飞书接口响应无效")
        try:
            code = int(payload.get("code") or 0)
        except (TypeError, ValueError):
            code = -1
        if code != 0:
            raise ValueError("飞书接口拒绝请求，请检查应用权限与目标资源授权")
        data = payload.get("data")
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _records_path(app_token: str, table_id: str) -> str:
        return f"/bitable/v1/apps/{quote(app_token, safe='')}/tables/{quote(table_id, safe='')}/records"
