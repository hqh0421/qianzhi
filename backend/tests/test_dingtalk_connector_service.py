from datetime import UTC, datetime

import pytest

from app.services.dingtalk_connector_service import DingTalkConnectorService


class FakeWorkspaceConnections:
    def __init__(self):
        self.calls: list[dict[str, str]] = []

    async def get_access_token(self, **kwargs):
        self.calls.append(kwargs)
        return object(), "server-only-dingtalk-token"


def build_service() -> DingTalkConnectorService:
    service = DingTalkConnectorService(None)
    service._connections = FakeWorkspaceConnections()
    return service


@pytest.mark.asyncio
async def test_group_message_uses_robot_endpoint_and_hides_access_token() -> None:
    service = build_service()
    requests: list[dict] = []

    async def request_json(**kwargs):
        requests.append(kwargs)
        return {"processQueryKey": "query-key"}

    service._request_json = request_json
    result = await service.send_group_message(
        workspace_id="workspace-a",
        actor_user_id="user-a",
        connection_id="connection-a",
        robot_code="robot-code",
        open_conversation_id="conversation-id",
        title="项目进展",
        text="已完成",
    )

    assert service._connections.calls[0]["provider"] == "dingtalk"
    assert requests[0]["path"] == "/v1.0/robot/groupMessages/send"
    assert requests[0]["json_body"]["robotCode"] == "robot-code"
    assert requests[0]["json_body"]["openConversationId"] == "conversation-id"
    assert result == {"processQueryKey": "query-key"}
    assert "server-only-dingtalk-token" not in str(result)


@pytest.mark.asyncio
async def test_group_message_rejects_at_all_before_leasing_a_token() -> None:
    service = build_service()

    with pytest.raises(ValueError, match="@所有人"):
        await service.send_group_message(
            workspace_id="workspace-a",
            actor_user_id="user-a",
            connection_id="connection-a",
            robot_code="robot-code",
            open_conversation_id="conversation-id",
            title="通知",
            text="@all 请查看",
        )

    assert service._connections.calls == []


@pytest.mark.asyncio
async def test_create_todo_uses_union_id_path_operator_and_millisecond_due_time() -> None:
    service = build_service()
    requests: list[dict] = []

    async def request_json(**kwargs):
        requests.append(kwargs)
        return {
            "id": "task-a",
            "subject": "跟进客户",
            "sourceId": "stable-source-id",
            "createdTime": 123,
        }

    service._request_json = request_json
    due_at = datetime(2026, 7, 31, 4, 0, tzinfo=UTC)
    result = await service.create_todo(
        workspace_id="workspace-a",
        actor_user_id="user-a",
        connection_id="connection-a",
        union_id="union/id",
        subject="跟进客户",
        executor_ids=[" executor-a ", "", "executor-b"],
        source_id="stable-source-id",
        description="准备报价",
        due_at=due_at,
        priority=30,
    )

    request = requests[0]
    assert request["path"] == "/v1.0/todo/users/union%2Fid/tasks"
    assert request["params"] == {"operatorId": "union/id"}
    assert request["json_body"] == {
        "subject": "跟进客户",
        "creatorId": "union/id",
        "executorIds": ["executor-a", "executor-b"],
        "sourceId": "stable-source-id",
        "priority": 30,
        "description": "准备报价",
        "dueTime": int(due_at.timestamp() * 1000),
    }
    assert result["taskId"] == "task-a"
