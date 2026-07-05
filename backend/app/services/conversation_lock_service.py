"""Conversation-level concurrency lock service.

Prevents concurrent execution of agent chat on the same conversation/workflow,
following the same pattern as workflow_service.py's concurrency control.
"""

from __future__ import annotations

import asyncio
from typing import Any

from app.libs.logging import get_logger

logger = get_logger("service.conversation_lock")


class ConversationLockError(RuntimeError):
    """Raised when a conversation lock cannot be acquired."""

    def __init__(self, conversation_id: str):
        self.conversation_id = conversation_id
        super().__init__(
            f"对话 {conversation_id} 正在处理中，请稍后再试。"
        )


_conversation_lock = asyncio.Lock()
_active_conversations: dict[str, asyncio.Lock] = {}


async def acquire_conversation_lock(conversation_id: str) -> None:
    """Acquire a lock for the given conversation.

    Args:
        conversation_id: The conversation ID to lock

    Raises:
        ConversationLockError: If the conversation is already locked
    """
    async with _conversation_lock:
        if conversation_id in _active_conversations:
            lock = _active_conversations[conversation_id]
            if lock.locked():
                logger.warning(
                    "Conversation lock failed: conversation=%s already locked",
                    conversation_id,
                )
                raise ConversationLockError(conversation_id)
        else:
            lock = asyncio.Lock()
            _active_conversations[conversation_id] = lock

    await lock.acquire()
    logger.debug(
        "Conversation lock acquired: conversation=%s",
        conversation_id,
    )


async def release_conversation_lock(conversation_id: str) -> None:
    """Release the lock for the given conversation.

    Args:
        conversation_id: The conversation ID to unlock
    """
    async with _conversation_lock:
        lock = _active_conversations.get(conversation_id)
        if lock and lock.locked():
            lock.release()
            logger.debug(
                "Conversation lock released: conversation=%s",
                conversation_id,
            )

        # Clean up if no longer needed
        if conversation_id in _active_conversations:
            lock = _active_conversations[conversation_id]
            if not lock.locked():
                del _active_conversations[conversation_id]


class ConversationLockContext:
    """Context manager for conversation locking."""

    def __init__(self, conversation_id: str):
        self.conversation_id = conversation_id

    async def __aenter__(self) -> "ConversationLockContext":
        await acquire_conversation_lock(self.conversation_id)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        await release_conversation_lock(self.conversation_id)
