from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.repositories.conversation_repository import ConversationRepository


@pytest.mark.asyncio
async def test_truncate_from_user_message_clears_tail_memory_and_first_turn_title() -> None:
    session = MagicMock()
    session.execute = AsyncMock()
    session.flush = AsyncMock()
    prior_count_result = MagicMock()
    prior_count_result.scalar_one.return_value = 0
    delete_result = MagicMock()
    delete_result.rowcount = 4
    session.execute.side_effect = [prior_count_result, delete_result]

    conversation = SimpleNamespace(
        id="conv-1",
        title="旧问题标题",
        summary="旧摘要",
        memory={"context_summary": "旧上下文", "autoTitleGenerated": True},
    )
    message = SimpleNamespace(
        id="msg-1",
        conversation_id="conv-1",
        role="user",
        created_at=datetime(2026, 7, 30, tzinfo=UTC),
    )

    deleted = await ConversationRepository(session).truncate_from_user_message(
        conversation,
        message,
    )

    assert deleted == 4
    assert conversation.title == "新对话"
    assert conversation.summary == ""
    assert conversation.memory == {}
    session.add.assert_called_once_with(conversation)
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_truncate_from_user_message_rejects_assistant_message() -> None:
    session = MagicMock()
    message = SimpleNamespace(
        id="msg-2",
        conversation_id="conv-1",
        role="assistant",
        created_at=datetime(2026, 7, 30, tzinfo=UTC),
    )

    with pytest.raises(ValueError, match="用户消息"):
        await ConversationRepository(session).truncate_from_user_message(
            SimpleNamespace(id="conv-1"),
            message,
        )


@pytest.mark.asyncio
async def test_update_list_entry_renames_and_pins_conversation() -> None:
    session = MagicMock()
    session.flush = AsyncMock()
    conversation = SimpleNamespace(
        id="conv-1",
        title="旧名称",
        pinned_at=None,
    )

    updated = await ConversationRepository(session).update_list_entry(
        conversation,
        title="  新名称  ",
        pinned=True,
    )

    assert updated is conversation
    assert conversation.title == "新名称"
    assert conversation.pinned_at is not None
    session.add.assert_called_once_with(conversation)
    session.flush.assert_awaited_once()
