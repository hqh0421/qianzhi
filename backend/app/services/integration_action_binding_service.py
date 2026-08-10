"""Explicit Agent action bindings for personal and workspace integrations."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult
from app.models.integration_action_binding import IntegrationActionBinding
from app.repositories.integration_action_binding_repository import IntegrationActionBindingRepository
from app.repositories.integration_oauth_repository import IntegrationOAuthRepository
from app.schemas.model import BaseSchema
from app.services import identity_service
from app.services.dingtalk_connector_service import DingTalkConnectorService
from app.services.feishu_connector_service import FEISHU_RECEIVE_ID_TYPES, FeishuConnectorService
from app.services.gmail_connector_service import GmailConnectorService
from app.services.google_calendar_connector_service import GoogleCalendarConnectorService
from app.services.integration_oauth_service import (
    GMAIL_COMPOSE_SCOPE,
    GMAIL_SEND_SCOPE,
    GOOGLE_CALENDAR_EVENTS_SCOPE,
    GOOGLE_CALENDAR_READONLY_SCOPE,
)

GMAIL_SEARCH_MESSAGES_ACTION = "gmail.search_messages"
GMAIL_READ_MESSAGE_ACTION = "gmail.read_message"
GMAIL_CREATE_DRAFT_ACTION = "gmail.create_draft"
GMAIL_SEND_MESSAGE_ACTION = "gmail.send_message"
GOOGLE_CALENDAR_LIST_EVENTS_ACTION = "google-calendar.list_events"
GOOGLE_CALENDAR_FIND_FREE_TIME_ACTION = "google-calendar.find_free_time"
GOOGLE_CALENDAR_CREATE_EVENT_ACTION = "google-calendar.create_event"
GOOGLE_CALENDAR_UPDATE_EVENT_ACTION = "google-calendar.update_event"
FEISHU_SEND_MESSAGE_ACTION = "feishu.send_message"
FEISHU_BITABLE_LIST_RECORDS_ACTION = "feishu.bitable.list_records"
FEISHU_BITABLE_CREATE_RECORD_ACTION = "feishu.bitable.create_record"
FEISHU_BITABLE_UPDATE_RECORD_ACTION = "feishu.bitable.update_record"
FEISHU_DOCS_READ_ACTION = "feishu.docs.read"
DINGTALK_SEND_GROUP_MESSAGE_ACTION = "dingtalk.send_group_message"
DINGTALK_CREATE_TODO_ACTION = "dingtalk.create_todo"

ACTION_SPECS: dict[str, dict[str, Any]] = {
    GMAIL_SEARCH_MESSAGES_ACTION: {"provider": "gmail", "approval_mode": "not_required"},
    GMAIL_READ_MESSAGE_ACTION: {"provider": "gmail", "approval_mode": "not_required"},
    GMAIL_CREATE_DRAFT_ACTION: {
        "provider": "gmail",
        "approval_mode": "always",
        "required_scope": GMAIL_COMPOSE_SCOPE,
    },
    GMAIL_SEND_MESSAGE_ACTION: {
        "provider": "gmail",
        "approval_mode": "always",
        "required_scope": GMAIL_SEND_SCOPE,
    },
    GOOGLE_CALENDAR_LIST_EVENTS_ACTION: {
        "provider": "google-calendar",
        "approval_mode": "not_required",
        "required_scope": GOOGLE_CALENDAR_READONLY_SCOPE,
    },
    GOOGLE_CALENDAR_FIND_FREE_TIME_ACTION: {
        "provider": "google-calendar",
        "approval_mode": "not_required",
        "required_scope": GOOGLE_CALENDAR_READONLY_SCOPE,
    },
    GOOGLE_CALENDAR_CREATE_EVENT_ACTION: {
        "provider": "google-calendar",
        "approval_mode": "always",
        "required_scope": GOOGLE_CALENDAR_EVENTS_SCOPE,
    },
    GOOGLE_CALENDAR_UPDATE_EVENT_ACTION: {
        "provider": "google-calendar",
        "approval_mode": "always",
        "required_scope": GOOGLE_CALENDAR_EVENTS_SCOPE,
    },
    FEISHU_SEND_MESSAGE_ACTION: {"provider": "feishu", "approval_mode": "always"},
    FEISHU_BITABLE_LIST_RECORDS_ACTION: {"provider": "feishu", "approval_mode": "not_required"},
    FEISHU_BITABLE_CREATE_RECORD_ACTION: {"provider": "feishu", "approval_mode": "always"},
    FEISHU_BITABLE_UPDATE_RECORD_ACTION: {"provider": "feishu", "approval_mode": "always"},
    FEISHU_DOCS_READ_ACTION: {"provider": "feishu", "approval_mode": "not_required"},
    DINGTALK_SEND_GROUP_MESSAGE_ACTION: {"provider": "dingtalk", "approval_mode": "always"},
    DINGTALK_CREATE_TODO_ACTION: {"provider": "dingtalk", "approval_mode": "always"},
}


class GmailSearchMessagesInput(BaseSchema):
    query: str = Field(
        default="", max_length=500, title="搜索条件", description="可选 Gmail 搜索条件，例如 from:alice@example.com"
    )
    max_results: int = Field(default=10, alias="maxResults", ge=1, le=20, title="最大结果数")
    page_token: str = Field(default="", alias="pageToken", max_length=512, title="下一页标记")


class GmailReadMessageInput(BaseSchema):
    message_id: str = Field(alias="messageId", min_length=1, max_length=512, title="邮件 ID")


class GmailComposeInput(BaseSchema):
    to: list[str] = Field(min_length=1, max_length=50, title="收件人", description="收件人邮箱地址列表")
    cc: list[str] = Field(default_factory=list, max_length=50, title="抄送")
    bcc: list[str] = Field(default_factory=list, max_length=50, title="密送")
    subject: str = Field(min_length=1, max_length=998, title="邮件主题")
    body_text: str = Field(alias="bodyText", min_length=1, max_length=100_000, title="邮件正文")


class GoogleCalendarListEventsInput(BaseSchema):
    calendar_id: str = Field(default="primary", alias="calendarId", min_length=1, max_length=512, title="日历 ID")
    time_min: datetime | None = Field(default=None, alias="timeMin", title="开始时间")
    time_max: datetime | None = Field(default=None, alias="timeMax", title="结束时间")
    query: str = Field(default="", max_length=500, title="搜索关键词")
    max_results: int = Field(default=20, alias="maxResults", ge=1, le=50, title="最大结果数")
    page_token: str = Field(default="", alias="pageToken", max_length=512, title="下一页标记")


class GoogleCalendarFindFreeTimeInput(BaseSchema):
    calendar_ids: list[str] = Field(
        default_factory=lambda: ["primary"], alias="calendarIds", min_length=1, max_length=20
    )
    time_min: datetime = Field(alias="timeMin", title="开始时间")
    time_max: datetime = Field(alias="timeMax", title="结束时间")
    time_zone: str = Field(default="UTC", alias="timeZone", min_length=1, max_length=100)


class GoogleCalendarCreateEventInput(BaseSchema):
    calendar_id: str = Field(default="primary", alias="calendarId", min_length=1, max_length=512)
    summary: str = Field(min_length=1, max_length=1024, title="日程标题")
    start_at: datetime = Field(alias="startAt", title="开始时间")
    end_at: datetime = Field(alias="endAt", title="结束时间")
    time_zone: str = Field(default="UTC", alias="timeZone", min_length=1, max_length=100)
    description: str = Field(default="", max_length=20_000, title="日程说明")
    attendees: list[str] = Field(default_factory=list, max_length=100, title="参与人邮箱")
    idempotency_key: str = Field(alias="idempotencyKey", min_length=8, max_length=128, title="幂等键")


class GoogleCalendarUpdateEventInput(BaseSchema):
    calendar_id: str = Field(default="primary", alias="calendarId", min_length=1, max_length=512)
    event_id: str = Field(alias="eventId", min_length=1, max_length=1024, title="事件 ID")
    summary: str | None = Field(default=None, min_length=1, max_length=1024)
    start_at: datetime | None = Field(default=None, alias="startAt")
    end_at: datetime | None = Field(default=None, alias="endAt")
    time_zone: str | None = Field(default=None, alias="timeZone", min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=20_000)
    attendees: list[str] | None = Field(default=None, max_length=100)


class FeishuSendMessageInput(BaseSchema):
    receive_id_type: Literal["chat_id", "open_id", "user_id", "union_id", "email"] = Field(
        alias="receiveIdType", title="接收者类型"
    )
    receive_id: str = Field(alias="receiveId", min_length=1, max_length=256, title="接收者 ID")
    text: str = Field(min_length=1, max_length=20_000, title="消息正文")


class FeishuBitableListRecordsInput(BaseSchema):
    app_token: str = Field(alias="appToken", min_length=1, max_length=256, title="多维表格 App Token")
    table_id: str = Field(alias="tableId", min_length=1, max_length=256, title="数据表 ID")
    page_size: int = Field(default=20, alias="pageSize", ge=1, le=100, title="每页数量")
    page_token: str = Field(default="", alias="pageToken", max_length=512, title="下一页标记")
    filter_expression: str = Field(default="", alias="filter", max_length=2_000, title="筛选条件")


class FeishuBitableWriteInput(BaseSchema):
    app_token: str = Field(alias="appToken", min_length=1, max_length=256, title="多维表格 App Token")
    table_id: str = Field(alias="tableId", min_length=1, max_length=256, title="数据表 ID")
    fields: dict[str, Any] = Field(title="记录字段")
    client_token: str = Field(
        alias="clientToken",
        min_length=8,
        max_length=64,
        title="幂等键",
        description="本次写入的唯一幂等键；重试必须复用同一个值",
    )


class FeishuBitableUpdateInput(FeishuBitableWriteInput):
    record_id: str = Field(alias="recordId", min_length=1, max_length=256, title="记录 ID")


class FeishuReadDocumentInput(BaseSchema):
    document_id: str = Field(alias="documentId", min_length=1, max_length=256, title="文档 ID")


class DingTalkSendGroupMessageInput(BaseSchema):
    robot_code: str = Field(alias="robotCode", min_length=1, max_length=256, title="机器人编码")
    open_conversation_id: str = Field(alias="openConversationId", min_length=1, max_length=512, title="群会话 ID")
    title: str = Field(min_length=1, max_length=200, title="消息标题")
    text: str = Field(min_length=1, max_length=20_000, title="消息正文")


class DingTalkCreateTodoInput(BaseSchema):
    union_id: str = Field(alias="unionId", min_length=1, max_length=256, title="创建人 Union ID")
    subject: str = Field(min_length=1, max_length=200, title="待办主题")
    executor_ids: list[str] = Field(alias="executorIds", min_length=1, max_length=50, title="执行人 Union ID 列表")
    source_id: str = Field(
        alias="sourceId",
        min_length=8,
        max_length=128,
        title="幂等键",
        description="本次待办的唯一幂等键；重试必须复用同一个值",
    )
    description: str = Field(default="", max_length=5_000, title="待办说明")
    due_at: datetime | None = Field(default=None, alias="dueAt", title="截止时间")
    priority: Literal[10, 20, 30, 40] = Field(default=20, title="优先级")


class IntegrationActionBindingService:
    """Expose only actions explicitly enabled by the connection owner or an admin."""

    def __init__(self, session):
        self._session = session
        self._repo = IntegrationActionBindingRepository(session)
        self._connections = IntegrationOAuthRepository(session)

    async def list_for_user(self, workspace_id: str, user_id: str) -> list[IntegrationActionBinding]:
        return await self._repo.list_for_user(workspace_id, user_id)

    async def set_action_enabled(
        self,
        *,
        workspace_id: str,
        user_id: str,
        connection_id: str,
        action_id: str,
        enabled: bool,
        can_manage_workspace: bool = False,
    ) -> IntegrationActionBinding:
        spec = ACTION_SPECS.get(action_id)
        if spec is None:
            raise ValueError("不支持该集成动作")
        connection = await self._connections.get_connection_for_user(workspace_id, user_id, connection_id)
        if connection is None or connection.provider != spec["provider"]:
            raise ValueError("集成连接不存在、动作不匹配或无权访问")
        owner_user_id = getattr(connection, "owner_user_id", user_id)
        if owner_user_id is None and not can_manage_workspace:
            raise ValueError("只有具备 integration.manage 权限的成员可以配置工作区动作")
        if owner_user_id is not None and owner_user_id != user_id:
            raise ValueError("个人连接仅允许授权账号本人配置")
        if connection.status != "active":
            raise ValueError("集成连接需要重新授权或验证后才能启用动作")
        required_scope = spec.get("required_scope")
        granted_scopes = getattr(connection, "granted_scopes", [])
        if enabled and required_scope and required_scope not in granted_scopes:
            raise ValueError("当前连接缺少该动作所需权限，请断开后重新授权")
        return await self._repo.upsert(
            {
                "id": uuid4().hex,
                "workspace_id": workspace_id,
                "connection_id": connection.id,
                "owner_user_id": owner_user_id,
                "action_id": action_id,
                "enabled": enabled,
                "exposed": enabled,
                "approval_mode": str(spec["approval_mode"]),
            }
        )

    async def set_gmail_search_messages_enabled(self, **kwargs) -> IntegrationActionBinding:
        return await self.set_action_enabled(action_id=GMAIL_SEARCH_MESSAGES_ACTION, **kwargs)

    async def set_gmail_read_message_enabled(self, **kwargs) -> IntegrationActionBinding:
        return await self.set_action_enabled(action_id=GMAIL_READ_MESSAGE_ACTION, **kwargs)

    async def build_agent_tools(self, workspace_id: str, user_id: str) -> list[AgentToolDefinition]:
        builders = {
            GMAIL_SEARCH_MESSAGES_ACTION: self._build_gmail_search_tool,
            GMAIL_READ_MESSAGE_ACTION: self._build_gmail_read_tool,
            GMAIL_CREATE_DRAFT_ACTION: self._build_gmail_draft_tool,
            GMAIL_SEND_MESSAGE_ACTION: self._build_gmail_send_tool,
            GOOGLE_CALENDAR_LIST_EVENTS_ACTION: self._build_google_calendar_list_tool,
            GOOGLE_CALENDAR_FIND_FREE_TIME_ACTION: self._build_google_calendar_free_time_tool,
            GOOGLE_CALENDAR_CREATE_EVENT_ACTION: self._build_google_calendar_create_tool,
            GOOGLE_CALENDAR_UPDATE_EVENT_ACTION: self._build_google_calendar_update_tool,
            FEISHU_SEND_MESSAGE_ACTION: self._build_feishu_send_tool,
            FEISHU_BITABLE_LIST_RECORDS_ACTION: self._build_feishu_bitable_list_tool,
            FEISHU_BITABLE_CREATE_RECORD_ACTION: self._build_feishu_bitable_create_tool,
            FEISHU_BITABLE_UPDATE_RECORD_ACTION: self._build_feishu_bitable_update_tool,
            FEISHU_DOCS_READ_ACTION: self._build_feishu_document_read_tool,
            DINGTALK_SEND_GROUP_MESSAGE_ACTION: self._build_dingtalk_send_tool,
            DINGTALK_CREATE_TODO_ACTION: self._build_dingtalk_todo_tool,
        }
        tools: list[AgentToolDefinition] = []
        # Retain disconnected bindings for management, but never expose their
        # actions to Agent/workflow execution.
        for binding in await self._repo.list_active_for_user(workspace_id, user_id):
            builder = builders.get(binding.action_id)
            if binding.enabled and binding.exposed and builder is not None:
                tools.append(builder(binding))
        return tools

    @staticmethod
    def _actor(binding: IntegrationActionBinding, payload: dict) -> str | None:
        actor_user_id = str(payload.get("actor_user_id") or "").strip()
        if not actor_user_id:
            return None
        if binding.owner_user_id is not None and actor_user_id != binding.owner_user_id:
            return None
        return actor_user_id

    @staticmethod
    def _actor_rejected() -> AgentToolExecutionResult:
        return AgentToolExecutionResult(
            ok=False,
            summary="集成连接不允许当前账号使用",
            errors=["missing or mismatched trusted actor context"],
        )

    async def _audit(
        self,
        session,
        binding: IntegrationActionBinding,
        actor_user_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if session is None:
            return
        await identity_service.append_audit_log(
            session,
            workspace_id=binding.workspace_id,
            actor_id=actor_user_id,
            action="integration.action_executed",
            resource_type="integration_action_binding",
            resource_id=binding.id,
            metadata={
                "provider": binding.action_id.split(".", 1)[0],
                "actionId": binding.action_id,
                **(metadata or {}),
            },
        )

    @staticmethod
    def _definition(
        *,
        binding: IntegrationActionBinding,
        name: str,
        title: str,
        description: str,
        service: str,
        input_model: type[BaseSchema],
        executor,
        read_only: bool,
    ) -> AgentToolDefinition:
        return AgentToolDefinition(
            name=f"{name}_{binding.connection_id.replace('-', '')[:16]}",
            title=title,
            description=description,
            category="integration",
            service=service,
            input_model=input_model,
            executor=executor,
            defer_loading=True,
            params={
                "integrationAction": binding.action_id,
                "connectionId": binding.connection_id,
                "readOnly": read_only,
                "approvalMode": binding.approval_mode,
            },
        )

    def _build_gmail_search_tool(self, binding: IntegrationActionBinding) -> AgentToolDefinition:
        async def executor(payload: dict, session) -> AgentToolExecutionResult:
            actor = self._actor(binding, payload)
            if actor is None:
                return self._actor_rejected()
            result = await GmailConnectorService(session).list_messages(
                workspace_id=binding.workspace_id,
                user_id=actor,
                connection_id=binding.connection_id,
                query=str(payload.get("query") or ""),
                max_results=int(payload.get("max_results") or 10),
                page_token=str(payload.get("page_token") or ""),
            )
            await self._audit(session, binding, actor, {"resultCount": len(result["messages"])})
            return AgentToolExecutionResult(
                ok=True,
                summary=f"已从 Gmail 读取 {len(result['messages'])} 封邮件摘要",
                data=result,
            )

        return self._definition(
            binding=binding,
            name="gmail_search_messages",
            title="搜索 Gmail 邮件",
            description="读取当前已授权 Gmail 账号的邮件摘要；不返回正文、附件或访问令牌。",
            service="gmail",
            input_model=GmailSearchMessagesInput,
            executor=executor,
            read_only=True,
        )

    def _build_gmail_read_tool(self, binding: IntegrationActionBinding) -> AgentToolDefinition:
        async def executor(payload: dict, session) -> AgentToolExecutionResult:
            actor = self._actor(binding, payload)
            if actor is None:
                return self._actor_rejected()
            result = await GmailConnectorService(session).get_message(
                workspace_id=binding.workspace_id,
                user_id=actor,
                connection_id=binding.connection_id,
                message_id=str(payload.get("message_id", payload.get("messageId", "")) or ""),
            )
            await self._audit(session, binding, actor)
            return AgentToolExecutionResult(ok=True, summary="已读取 Gmail 邮件正文", data=result)

        return self._definition(
            binding=binding,
            name="gmail_read_message",
            title="读取 Gmail 邮件",
            description="读取指定邮件的纯文本正文和元数据；不返回附件、HTML 源码或访问令牌。",
            service="gmail",
            input_model=GmailReadMessageInput,
            executor=executor,
            read_only=True,
        )

    def _build_gmail_draft_tool(self, binding: IntegrationActionBinding) -> AgentToolDefinition:
        async def executor(payload: dict, session) -> AgentToolExecutionResult:
            actor = self._actor(binding, payload)
            if actor is None:
                return self._actor_rejected()
            result = await GmailConnectorService(session).create_draft(
                workspace_id=binding.workspace_id,
                user_id=actor,
                connection_id=binding.connection_id,
                to=payload["to"],
                cc=payload["cc"],
                bcc=payload["bcc"],
                subject=payload["subject"],
                body_text=payload["body_text"],
            )
            await self._audit(
                session,
                binding,
                actor,
                {"recipientCount": len(payload["to"]) + len(payload["cc"]) + len(payload["bcc"])},
            )
            return AgentToolExecutionResult(ok=True, summary="已创建 Gmail 草稿", data=result)

        return self._definition(
            binding=binding,
            name="gmail_create_draft",
            title="创建 Gmail 草稿",
            description="创建一封纯文本 Gmail 草稿；执行前必须由用户确认收件人、主题和正文。",
            service="gmail",
            input_model=GmailComposeInput,
            executor=executor,
            read_only=False,
        )

    def _build_gmail_send_tool(self, binding: IntegrationActionBinding) -> AgentToolDefinition:
        async def executor(payload: dict, session) -> AgentToolExecutionResult:
            actor = self._actor(binding, payload)
            if actor is None:
                return self._actor_rejected()
            result = await GmailConnectorService(session).send_message(
                workspace_id=binding.workspace_id,
                user_id=actor,
                connection_id=binding.connection_id,
                to=payload["to"],
                cc=payload["cc"],
                bcc=payload["bcc"],
                subject=payload["subject"],
                body_text=payload["body_text"],
            )
            await self._audit(
                session,
                binding,
                actor,
                {"recipientCount": len(payload["to"]) + len(payload["cc"]) + len(payload["bcc"])},
            )
            return AgentToolExecutionResult(ok=True, summary="Gmail 邮件已发送", data=result)

        return self._definition(
            binding=binding,
            name="gmail_send_message",
            title="发送 Gmail 邮件",
            description="向明确收件人发送纯文本 Gmail 邮件；每次发送都必须由用户确认。",
            service="gmail",
            input_model=GmailComposeInput,
            executor=executor,
            read_only=False,
        )

    def _build_google_calendar_list_tool(self, binding: IntegrationActionBinding) -> AgentToolDefinition:
        async def executor(payload: dict, session) -> AgentToolExecutionResult:
            actor = self._actor(binding, payload)
            if actor is None:
                return self._actor_rejected()
            time_min = payload.get("time_min")
            time_max = payload.get("time_max")
            result = await GoogleCalendarConnectorService(session).list_events(
                workspace_id=binding.workspace_id,
                user_id=actor,
                connection_id=binding.connection_id,
                calendar_id=payload["calendar_id"],
                time_min=time_min.isoformat() if isinstance(time_min, datetime) else "",
                time_max=time_max.isoformat() if isinstance(time_max, datetime) else "",
                query=payload["query"],
                max_results=payload["max_results"],
                page_token=payload["page_token"],
            )
            await self._audit(session, binding, actor, {"resultCount": len(result["events"])})
            return AgentToolExecutionResult(
                ok=True,
                summary=f"已读取 {len(result['events'])} 条 Google 日历事件",
                data=result,
            )

        return self._definition(
            binding=binding,
            name="google_calendar_list_events",
            title="查询 Google 日历事件",
            description="按时间范围和关键词读取已授权日历中的事件摘要。",
            service="google-calendar",
            input_model=GoogleCalendarListEventsInput,
            executor=executor,
            read_only=True,
        )

    def _build_google_calendar_free_time_tool(self, binding: IntegrationActionBinding) -> AgentToolDefinition:
        async def executor(payload: dict, session) -> AgentToolExecutionResult:
            actor = self._actor(binding, payload)
            if actor is None:
                return self._actor_rejected()
            result = await GoogleCalendarConnectorService(session).find_free_time(
                workspace_id=binding.workspace_id,
                user_id=actor,
                connection_id=binding.connection_id,
                calendar_ids=payload["calendar_ids"],
                time_min=payload["time_min"].isoformat(),
                time_max=payload["time_max"].isoformat(),
                time_zone=payload["time_zone"],
            )
            await self._audit(session, binding, actor, {"calendarCount": len(payload["calendar_ids"])})
            return AgentToolExecutionResult(ok=True, summary="已查询 Google 日历忙闲时间", data=result)

        return self._definition(
            binding=binding,
            name="google_calendar_find_free_time",
            title="查询 Google 日历忙闲",
            description="读取一个或多个已授权日历在指定时间范围内的忙闲区间。",
            service="google-calendar",
            input_model=GoogleCalendarFindFreeTimeInput,
            executor=executor,
            read_only=True,
        )

    def _build_google_calendar_create_tool(self, binding: IntegrationActionBinding) -> AgentToolDefinition:
        async def executor(payload: dict, session) -> AgentToolExecutionResult:
            actor = self._actor(binding, payload)
            if actor is None:
                return self._actor_rejected()
            result = await GoogleCalendarConnectorService(session).create_event(
                workspace_id=binding.workspace_id,
                user_id=actor,
                connection_id=binding.connection_id,
                calendar_id=payload["calendar_id"],
                summary=payload["summary"],
                start_date_time=payload["start_at"].isoformat(),
                end_date_time=payload["end_at"].isoformat(),
                time_zone=payload["time_zone"],
                idempotency_key=payload["idempotency_key"],
                description=payload["description"],
                attendees=payload["attendees"],
            )
            await self._audit(
                session,
                binding,
                actor,
                {"eventId": result["id"], "attendeeCount": len(payload["attendees"])},
            )
            return AgentToolExecutionResult(ok=True, summary="已创建 Google 日历事件", data=result)

        return self._definition(
            binding=binding,
            name="google_calendar_create_event",
            title="创建 Google 日历事件",
            description="创建带幂等键的日历事件；每次写入都必须确认标题、时间和参与人。",
            service="google-calendar",
            input_model=GoogleCalendarCreateEventInput,
            executor=executor,
            read_only=False,
        )

    def _build_google_calendar_update_tool(self, binding: IntegrationActionBinding) -> AgentToolDefinition:
        async def executor(payload: dict, session) -> AgentToolExecutionResult:
            actor = self._actor(binding, payload)
            if actor is None:
                return self._actor_rejected()
            start_at = payload.get("start_at")
            end_at = payload.get("end_at")
            result = await GoogleCalendarConnectorService(session).update_event(
                workspace_id=binding.workspace_id,
                user_id=actor,
                connection_id=binding.connection_id,
                calendar_id=payload["calendar_id"],
                event_id=payload["event_id"],
                summary=payload.get("summary"),
                start_date_time=start_at.isoformat() if isinstance(start_at, datetime) else None,
                end_date_time=end_at.isoformat() if isinstance(end_at, datetime) else None,
                time_zone=payload.get("time_zone"),
                description=payload.get("description"),
                attendees=payload.get("attendees"),
            )
            await self._audit(session, binding, actor, {"eventId": result["id"]})
            return AgentToolExecutionResult(ok=True, summary="已更新 Google 日历事件", data=result)

        return self._definition(
            binding=binding,
            name="google_calendar_update_event",
            title="更新 Google 日历事件",
            description="更新指定日历事件；每次写入都必须确认事件和变更内容。",
            service="google-calendar",
            input_model=GoogleCalendarUpdateEventInput,
            executor=executor,
            read_only=False,
        )

    def _build_feishu_send_tool(self, binding: IntegrationActionBinding) -> AgentToolDefinition:
        async def executor(payload: dict, session) -> AgentToolExecutionResult:
            actor = self._actor(binding, payload)
            if actor is None:
                return self._actor_rejected()
            if payload["receive_id_type"] not in FEISHU_RECEIVE_ID_TYPES:
                return AgentToolExecutionResult(ok=False, summary="飞书收件人类型无效")
            result = await FeishuConnectorService(session).send_message(
                workspace_id=binding.workspace_id,
                actor_user_id=actor,
                connection_id=binding.connection_id,
                receive_id_type=payload["receive_id_type"],
                receive_id=payload["receive_id"],
                text=payload["text"],
            )
            await self._audit(
                session,
                binding,
                actor,
                {"receiveIdType": payload["receive_id_type"], "receiveId": payload["receive_id"]},
            )
            return AgentToolExecutionResult(ok=True, summary="飞书消息已发送", data=result)

        return self._definition(
            binding=binding,
            name="feishu_send_message",
            title="发送飞书消息",
            description="使用工作区机器人向一个明确目标发送文本消息；每次发送都必须确认。",
            service="feishu",
            input_model=FeishuSendMessageInput,
            executor=executor,
            read_only=False,
        )

    def _build_feishu_bitable_list_tool(self, binding: IntegrationActionBinding) -> AgentToolDefinition:
        async def executor(payload: dict, session) -> AgentToolExecutionResult:
            actor = self._actor(binding, payload)
            if actor is None:
                return self._actor_rejected()
            result = await FeishuConnectorService(session).list_bitable_records(
                workspace_id=binding.workspace_id,
                actor_user_id=actor,
                connection_id=binding.connection_id,
                app_token=payload["app_token"],
                table_id=payload["table_id"],
                page_size=payload["page_size"],
                page_token=payload["page_token"],
                filter_expression=payload["filter_expression"],
            )
            await self._audit(session, binding, actor, {"resultCount": len(result["records"])})
            return AgentToolExecutionResult(
                ok=True,
                summary=f"已读取 {len(result['records'])} 条飞书多维表格记录",
                data=result,
            )

        return self._definition(
            binding=binding,
            name="feishu_bitable_list_records",
            title="读取飞书多维表格",
            description="分页读取指定多维表格中的记录，最多返回 100 条。",
            service="feishu",
            input_model=FeishuBitableListRecordsInput,
            executor=executor,
            read_only=True,
        )

    def _build_feishu_bitable_create_tool(self, binding: IntegrationActionBinding) -> AgentToolDefinition:
        async def executor(payload: dict, session) -> AgentToolExecutionResult:
            actor = self._actor(binding, payload)
            if actor is None:
                return self._actor_rejected()
            result = await FeishuConnectorService(session).create_bitable_record(
                workspace_id=binding.workspace_id,
                actor_user_id=actor,
                connection_id=binding.connection_id,
                app_token=payload["app_token"],
                table_id=payload["table_id"],
                fields=payload["fields"],
                client_token=payload["client_token"],
            )
            await self._audit(session, binding, actor, {"recordId": result["recordId"]})
            return AgentToolExecutionResult(ok=True, summary="已创建飞书多维表格记录", data=result)

        return self._definition(
            binding=binding,
            name="feishu_bitable_create_record",
            title="新增飞书多维表格记录",
            description="向指定多维表格新增一条记录；执行前必须确认字段和值。",
            service="feishu",
            input_model=FeishuBitableWriteInput,
            executor=executor,
            read_only=False,
        )

    def _build_feishu_bitable_update_tool(self, binding: IntegrationActionBinding) -> AgentToolDefinition:
        async def executor(payload: dict, session) -> AgentToolExecutionResult:
            actor = self._actor(binding, payload)
            if actor is None:
                return self._actor_rejected()
            result = await FeishuConnectorService(session).update_bitable_record(
                workspace_id=binding.workspace_id,
                actor_user_id=actor,
                connection_id=binding.connection_id,
                app_token=payload["app_token"],
                table_id=payload["table_id"],
                record_id=payload["record_id"],
                fields=payload["fields"],
                client_token=payload["client_token"],
            )
            await self._audit(session, binding, actor, {"recordId": result["recordId"]})
            return AgentToolExecutionResult(ok=True, summary="已更新飞书多维表格记录", data=result)

        return self._definition(
            binding=binding,
            name="feishu_bitable_update_record",
            title="更新飞书多维表格记录",
            description="更新指定多维表格记录的字段；执行前必须确认记录与字段值。",
            service="feishu",
            input_model=FeishuBitableUpdateInput,
            executor=executor,
            read_only=False,
        )

    def _build_feishu_document_read_tool(self, binding: IntegrationActionBinding) -> AgentToolDefinition:
        async def executor(payload: dict, session) -> AgentToolExecutionResult:
            actor = self._actor(binding, payload)
            if actor is None:
                return self._actor_rejected()
            result = await FeishuConnectorService(session).read_document(
                workspace_id=binding.workspace_id,
                actor_user_id=actor,
                connection_id=binding.connection_id,
                document_id=payload["document_id"],
            )
            await self._audit(session, binding, actor, {"documentId": payload["document_id"]})
            return AgentToolExecutionResult(ok=True, summary="已读取飞书文档纯文本", data=result)

        return self._definition(
            binding=binding,
            name="feishu_docs_read",
            title="读取飞书文档",
            description="读取一个已授权飞书文档的受限纯文本片段和来源链接。",
            service="feishu",
            input_model=FeishuReadDocumentInput,
            executor=executor,
            read_only=True,
        )

    def _build_dingtalk_send_tool(self, binding: IntegrationActionBinding) -> AgentToolDefinition:
        async def executor(payload: dict, session) -> AgentToolExecutionResult:
            actor = self._actor(binding, payload)
            if actor is None:
                return self._actor_rejected()
            result = await DingTalkConnectorService(session).send_group_message(
                workspace_id=binding.workspace_id,
                actor_user_id=actor,
                connection_id=binding.connection_id,
                robot_code=payload["robot_code"],
                open_conversation_id=payload["open_conversation_id"],
                title=payload["title"],
                text=payload["text"],
            )
            await self._audit(
                session,
                binding,
                actor,
                {"openConversationId": payload["open_conversation_id"], "robotCode": payload["robot_code"]},
            )
            return AgentToolExecutionResult(ok=True, summary="钉钉群消息已发送", data=result)

        return self._definition(
            binding=binding,
            name="dingtalk_send_group_message",
            title="发送钉钉群消息",
            description="使用企业机器人向一个明确群聊发送 Markdown 消息；每次发送都必须确认。",
            service="dingtalk",
            input_model=DingTalkSendGroupMessageInput,
            executor=executor,
            read_only=False,
        )

    def _build_dingtalk_todo_tool(self, binding: IntegrationActionBinding) -> AgentToolDefinition:
        async def executor(payload: dict, session) -> AgentToolExecutionResult:
            actor = self._actor(binding, payload)
            if actor is None:
                return self._actor_rejected()
            result = await DingTalkConnectorService(session).create_todo(
                workspace_id=binding.workspace_id,
                actor_user_id=actor,
                connection_id=binding.connection_id,
                union_id=payload["union_id"],
                subject=payload["subject"],
                executor_ids=payload["executor_ids"],
                source_id=payload["source_id"],
                description=payload["description"],
                due_at=payload["due_at"],
                priority=payload["priority"],
            )
            await self._audit(
                session,
                binding,
                actor,
                {"taskId": result["taskId"], "executorCount": len(payload["executor_ids"])},
            )
            return AgentToolExecutionResult(ok=True, summary="已创建钉钉待办", data=result)

        return self._definition(
            binding=binding,
            name="dingtalk_create_todo",
            title="创建钉钉待办",
            description="为明确执行人创建一个带幂等键的钉钉待办；执行前必须确认。",
            service="dingtalk",
            input_model=DingTalkCreateTodoInput,
            executor=executor,
            read_only=False,
        )
