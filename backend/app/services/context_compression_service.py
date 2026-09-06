"""上下文压缩服务 - 长对话自动压缩历史消息。

当对话历史过长时，使用 LLM 对早期消息进行摘要压缩，
保留最近消息完整，压缩早期消息为摘要。
"""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.db_transaction import release_transaction_before_external_wait
from app.core.model.openai_provider import create_provider
from app.libs.logging import get_logger
from app.models.conversation import Conversation, ConversationMessage
from app.schemas.agent_runtime import AgentRuntimeMessage

logger = get_logger("service.context_compression")

# 压缩配置
COMPRESSION_THRESHOLD_TURNS = 15  # 超过 15 轮对话（30 条消息）触发压缩
KEEP_RECENT_TURNS = 5  # 保留最近 5 轮对话（10 条消息）
SUMMARY_MAX_LENGTH = 2000  # 摘要最大长度


async def compress_if_needed(
    session: AsyncSession,
    conversation: Conversation,
    messages: list[ConversationMessage],
    model_config: Any | None,
) -> list[AgentRuntimeMessage]:
    """如果需要，压缩历史消息。

    Args:
        session: 数据库 session
        conversation: 对话对象
        messages: 历史消息列表（从旧到新排序）
        model_config: 模型配置

    Returns:
        压缩后的 AgentRuntimeMessage 列表
    """
    # 过滤有效消息
    valid_messages = [
        msg for msg in messages if msg.role in {"user", "assistant", "system"} and (msg.content or "").strip()
    ]

    # 检查是否需要压缩
    total_turns = len(valid_messages) // 2  # 每轮对话包含 user + assistant
    if total_turns <= COMPRESSION_THRESHOLD_TURNS:
        logger.debug(
            "No compression needed: conversation=%s turns=%d threshold=%d",
            conversation.id,
            total_turns,
            COMPRESSION_THRESHOLD_TURNS,
        )
        return _to_runtime_messages(valid_messages)

    logger.info(
        "Compression triggered: conversation=%s turns=%d threshold=%d",
        conversation.id,
        total_turns,
        COMPRESSION_THRESHOLD_TURNS,
    )

    # 计算要压缩的消息范围
    keep_count = KEEP_RECENT_TURNS * 2  # 保留最近 N 轮
    to_compress = valid_messages[:-keep_count] if keep_count > 0 else valid_messages
    to_keep = valid_messages[-keep_count:] if keep_count > 0 else []

    # 生成或获取已有摘要
    existing_summary = conversation.memory.get("context_summary", "")
    existing_summary_hash = conversation.memory.get("summary_hash", "")

    # 计算当前要压缩内容的 hash，避免重复生成
    compress_content = "\n".join(f"{m.role}: {m.content}" for m in to_compress)
    content_hash = hashlib.md5(compress_content.encode()).hexdigest()[:16]

    if existing_summary and existing_summary_hash == content_hash:
        logger.info("Using cached summary for conversation=%s", conversation.id)
        new_summary = existing_summary
    else:
        # 生成新摘要
        await release_transaction_before_external_wait(session)
        new_summary = await _generate_summary(
            to_compress=to_compress,
            existing_summary=existing_summary,
            model_config=model_config,
        )

        # 保存摘要到 conversation.memory
        memory = conversation.memory or {}
        memory["context_summary"] = new_summary
        memory["summary_hash"] = content_hash
        memory["compressed_at_turn"] = total_turns
        memory["compressed_message_count"] = len(to_compress)

        conversation.memory = memory
        session.add(conversation)
        await session.flush()

        logger.info(
            "Summary generated and cached: conversation=%s hash=%s length=%d",
            conversation.id,
            content_hash,
            len(new_summary),
        )

    # 构建压缩后的消息列表
    result: list[AgentRuntimeMessage] = []

    # 添加摘要作为 system 消息
    if new_summary:
        result.append(
            AgentRuntimeMessage(
                role="system",
                content=f"[对话历史摘要]\n{new_summary}",
            )
        )

    # 添加保留的最近消息
    result.extend(_to_runtime_messages(to_keep))

    logger.info(
        "Compression complete: conversation=%s original=%d compressed=%d kept=%d",
        conversation.id,
        len(valid_messages),
        len(to_compress),
        len(to_keep),
    )

    return result


async def _generate_summary(
    to_compress: list[ConversationMessage],
    existing_summary: str,
    model_config: Any | None,
) -> str:
    """使用 LLM 生成对话摘要。"""

    # 构建要压缩的对话内容
    conversation_text = []
    for msg in to_compress:
        role_label = "用户" if msg.role == "user" else "助手"
        content = (msg.content or "").strip()
        if content:
            conversation_text.append(f"{role_label}: {content}")

    if not conversation_text:
        return existing_summary or ""

    # 构建摘要 prompt
    prompt_parts = []
    if existing_summary:
        prompt_parts.append(f"之前的对话摘要:\n{existing_summary}\n")
    prompt_parts.append("新的对话内容:")
    prompt_parts.append("\n".join(conversation_text))
    prompt_parts.append(
        "\n请生成一个简洁的对话摘要，保留关键信息、决策和上下文。摘要应该帮助理解对话历史，但不需要包含所有细节。"
    )

    prompt = "\n".join(prompt_parts)

    # 调用 LLM 生成摘要
    if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
        try:
            provider = create_provider(
                model_config.provider_id,
                model_config.base_url,
                model_config.api_key,
                is_full_url=getattr(model_config, "is_full_url", False),
            )
            response = await provider.chat_completion(
                model=model_config.model,
                messages=[
                    {"role": "system", "content": "你是一个对话摘要助手。请生成简洁、准确的对话摘要。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                max_tokens=1000,
            )
            summary = (response.text or "").strip()
            # 截断过长的摘要
            if len(summary) > SUMMARY_MAX_LENGTH:
                summary = summary[:SUMMARY_MAX_LENGTH] + "..."
            return summary
        except Exception as e:
            logger.warning("Failed to generate summary with LLM: %s", e)
            return _fallback_summary(to_compress, existing_summary)

    # Mock 模式或无模型配置时使用简单摘要
    return _fallback_summary(to_compress, existing_summary)


def _fallback_summary(
    to_compress: list[ConversationMessage],
    existing_summary: str,
) -> str:
    """简单的回退摘要（不调用 LLM）。"""
    parts = []
    if existing_summary:
        parts.append(existing_summary)

    # 提取关键信息
    user_messages = [m for m in to_compress if m.role == "user"]
    if user_messages:
        # 取前 3 个用户消息的前 100 字符
        user_topics = []
        for msg in user_messages[:3]:
            content = (msg.content or "").strip()[:100]
            if content:
                user_topics.append(content)
        if user_topics:
            parts.append(f"用户讨论的话题: {'; '.join(user_topics)}")

    summary = "\n".join(parts)
    if len(summary) > SUMMARY_MAX_LENGTH:
        summary = summary[:SUMMARY_MAX_LENGTH] + "..."
    return summary


def _to_runtime_messages(messages: list[ConversationMessage]) -> list[AgentRuntimeMessage]:
    """将 ConversationMessage 转换为 AgentRuntimeMessage。"""
    result = []
    for msg in messages:
        if msg.role not in {"user", "assistant", "system"}:
            continue
        content = (msg.content or "").strip()
        if not content:
            continue
        result.append(AgentRuntimeMessage(role=msg.role, content=content))
    return result
