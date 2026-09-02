"""Visual login-page detection for RPA browser tasks.

正则词表（``_ACCESS_CONTROL_PATTERN``）只能覆盖高频登录文案；"扫码登录"
"登录超时，请重新登录"这类站点个性化文案会漏网，导致工具把登录页误判为
``succeeded``。本模块用工作区已启用的多模态模型看页面截图兜底判断。

约定：一切异常都 fail-open（返回 None），绝不因检测自身故障阻塞 RPA 任务。
"""

from __future__ import annotations

import json
import logging
import re
from contextlib import suppress
from typing import Any
from urllib.parse import urlparse

from app.config import settings
from app.core.model.openai_provider import create_provider
from app.models.model_config import ModelConfig
from app.repositories.model_repository import ModelConfigRepository

logger = logging.getLogger(__name__)

_VISION_LOGIN_PROMPT = (
    "你是网页登录状态检测器。判断这张网页截图当前是否要求用户先登录或完成身份验证才能访问内容，"
    "典型特征：登录页、扫码登录二维码、账号密码输入框、'登录超时/会话过期/请先登录'类提示。"
    "如果页面已经展示了实际业务内容（文章、数据面板、列表等），则不算需要登录。"
    "只输出一个 JSON 对象，不要输出任何其他内容："
    '{"requiresLogin": true 或 false, "reason": "不超过30字的判断依据"}'
)

_SCREENSHOT_KEY = "screenshotBase64"


def extract_screenshot_base64(worker_steps: list[dict[str, Any]] | None) -> str:
    """Take the last screenshot payload from worker steps (empty string when absent)."""
    for step in reversed(list(worker_steps or [])):
        payload = str(step.get(_SCREENSHOT_KEY) or "").strip()
        if payload:
            return payload
    return ""


def strip_screenshot_payloads(worker_steps: list[dict[str, Any]] | None) -> None:
    """Drop base64 payloads so they never reach persistence or model context."""
    for step in list(worker_steps or []):
        step.pop(_SCREENSHOT_KEY, None)


async def resolve_vision_model_config(session: Any, workspace_id: str) -> ModelConfig | None:
    """Pick an enabled multimodal LLM: prefer the default one, then any enabled candidate."""
    configs = await ModelConfigRepository(session).list_all(workspace_id)
    candidates = [
        config
        for config in configs
        if config.enabled
        and config.model_type == "llm"
        and config.multimodal_enabled
        and config.provider_id != "mock"
        and (str(config.api_key or "").strip() or config.provider_id == "ollama")
    ]
    if not candidates:
        return None
    for config in candidates:
        if config.is_default:
            return config
    return candidates[0]


def _parse_requires_login(text: str) -> bool | None:
    payload_text = text or ""
    match = re.search(r"\{.*\}", payload_text, re.DOTALL)
    if match:
        with suppress(json.JSONDecodeError, ValueError):
            payload = json.loads(match.group(0))
            if isinstance(payload, dict):
                value = payload.get("requiresLogin")
                if value is None:
                    value = payload.get("requires_login")
                if isinstance(value, bool):
                    return value
                if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
                    return value.strip().lower() == "true"
    flag = re.search(r'"?requires[_\s]?login"?\s*[:：]\s*(true|false)', payload_text, re.IGNORECASE)
    if flag:
        return flag.group(1).lower() == "true"
    return None


async def vision_login_required(
    session: Any,
    *,
    workspace_id: str,
    screenshot_base64: str,
    url: str,
) -> bool | None:
    """Ask the workspace multimodal model whether the screenshot is a login page.

    Returns True (login required), False (not a login page) or None when the
    check is disabled/unavailable — callers must treat None as "unknown".
    """
    if not settings.rpa_vision_login_detection or not screenshot_base64:
        return None
    if session is None:
        return None
    try:
        config = await resolve_vision_model_config(session, workspace_id)
    except Exception:
        logger.warning("RPA vision login check: resolve model failed", exc_info=True)
        return None
    if config is None:
        logger.info(
            "RPA vision login check skipped: no multimodal model enabled (workspace=%s)",
            workspace_id,
        )
        return None
    origin = urlparse(url).netloc or url
    try:
        provider = create_provider(
            config.provider_id,
            config.base_url,
            config.api_key,
            is_full_url=getattr(config, "is_full_url", False),
        )
        try:
            response = await provider.chat_completion(
                model=config.model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": _VISION_LOGIN_PROMPT},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/png;base64,{screenshot_base64}"},
                            },
                        ],
                    }
                ],
                temperature=0,
                max_tokens=80,
            )
        finally:
            http_client = getattr(provider, "http_client", None)
            if http_client is not None:
                with suppress(Exception):
                    await http_client.aclose()
    except Exception:
        logger.warning("RPA vision login check failed: origin=%s model=%s", origin, config.model, exc_info=True)
        return None
    verdict = _parse_requires_login(response.text)
    logger.info(
        "RPA vision login check: origin=%s model=%s requiresLogin=%s reason=%s",
        origin,
        config.model,
        verdict,
        (response.text or "").strip()[:200],
    )
    return verdict
