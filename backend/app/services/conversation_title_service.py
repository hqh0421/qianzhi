"""Conversation title lifecycle helpers."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.db_transaction import release_transaction_before_external_wait
from app.core.model.openai_provider import create_provider
from app.libs.logging import get_logger, safe_log_preview
from app.models.conversation import Conversation
from app.repositories.conversation_repository import ConversationRepository

logger = get_logger("service.conversation_title")

DEFAULT_TITLES = {
    "新对话",
    "工作区智能体",
    "工作区助手",
    "工作流助手",
    "文件助手",
    "知识库助手",
}
MAX_TITLE_CHARS = 24


def is_auto_title_candidate(title: str | None) -> bool:
    value = (title or "").strip()
    if not value:
        return True
    return value in DEFAULT_TITLES or any(value.startswith(f"{item} ") for item in DEFAULT_TITLES)


async def auto_title_after_first_turn(
    session: AsyncSession,
    conversation: Conversation,
    repository: ConversationRepository,
    *,
    user_prompt: str,
    assistant_response: str,
    model_config: Any | None = None,
) -> str | None:
    """Generate a stable title after the first successful assistant turn."""

    try:
        if not is_auto_title_candidate(conversation.title):
            return None

        memory = dict(conversation.memory or {})
        if memory.get("autoTitleGenerated"):
            return None

        await release_transaction_before_external_wait(session)
        title = await _generate_title(user_prompt, assistant_response, model_config)
        if not title:
            return None

        memory.update(
            {
                "autoTitleGenerated": True,
                "autoTitleSource": "first_turn",
            }
        )
        await repository.update_metadata(conversation, title=title, memory=memory)
        await session.flush()
        logger.info(
            "Conversation title generated: conversation=%s title=%s prompt=%s",
            conversation.id,
            title,
            safe_log_preview(user_prompt, 200),
        )
        return title
    except Exception as exc:
        logger.warning(
            "Conversation title lifecycle skipped: conversation=%s error=%s",
            conversation.id,
            str(exc)[:200],
        )
        return None


async def _generate_title(
    user_prompt: str,
    assistant_response: str,
    model_config: Any | None,
) -> str:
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
                    {
                        "role": "system",
                        "content": (
                            "你负责给对话生成短标题。只输出标题本身，不要解释。"
                            "标题使用中文优先，6到16个汉字最佳，最多24个字符。"
                            "不要使用引号、句号、冒号或 Markdown。"
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"用户问题：{user_prompt[:800]}\n\n"
                            f"助手回复摘要：{assistant_response[:800]}\n\n"
                            "请生成这个对话的标题。"
                        ),
                    },
                ],
                temperature=0.2,
                max_tokens=64,
            )
            title = _sanitize_title(response.text or "")
            if title:
                return title
        except Exception as exc:
            logger.warning("Conversation title model generation failed: %s", str(exc)[:200])

    return _fallback_title(user_prompt)


def _sanitize_title(value: str) -> str:
    title = (value or "").strip()
    title = re.sub(r"^\s*(?:#{1,6}\s*|\d+[.)、]\s*|[-+]\s*)", "", title)
    title = re.sub(r"^[#\-\*\s\"'“”‘’《》]+", "", title)
    title = re.sub(r"[*_`~]+", "", title)
    title = re.sub(r"^(?:标题|对话标题)\s*[：:]\s*", "", title)
    title = re.sub(r"[\"'“”‘’《》。；;：:\s]+$", "", title)
    title = re.sub(r"\s+", " ", title)
    if not title:
        return ""
    return title[:MAX_TITLE_CHARS]


def _fallback_title(user_prompt: str) -> str:
    text = (user_prompt or "").strip()
    text = re.sub(r"^[\s，。！？、；：,.!?;:]+", "", text)
    text = re.sub(r"[\s，。！？、；：,.!?;:]+$", "", text)
    text = re.sub(
        r"^(请|帮我|帮忙|能不能|可以|我想|我要|麻烦你|麻烦|查询一下|查一下|总结一下|分析一下)",
        "",
        text,
    ).strip()
    text = re.split(r"[。！？\n\r?!.；;]", text, maxsplit=1)[0].strip()
    if len(text) > MAX_TITLE_CHARS:
        text = text[:MAX_TITLE_CHARS]
    return _sanitize_title(text) or "新对话"
