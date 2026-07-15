"""Model auth helpers."""

from __future__ import annotations

import unicodedata

from app.libs.logging import get_logger

logger = get_logger("model.auth")


def normalize_api_key(value: str | None) -> str:
    """Normalize user-entered API keys before building Authorization headers.

    Strips whitespace, quotes, and non-ASCII characters that would cause
    ``'ascii' codec can't encode`` errors in HTTP headers.
    """
    key = (value or "").strip().strip("\"'")
    if key.lower().startswith("bearer "):
        key = key[7:].strip()

    # 移除零宽字符和控制字符（BOM、零宽空格等）
    cleaned = "".join(ch for ch in key if unicodedata.category(ch) not in ("Cc", "Cf", "Cs", "Co", "Cn"))

    try:
        cleaned.encode("ascii")
    except UnicodeEncodeError:
        # 移除非 ASCII 字符并记录警告
        logger.warning(
            "API key contains non-ASCII characters (len=%d), stripping them to avoid HTTP header encoding errors",
            len(cleaned),
        )
        cleaned = cleaned.encode("ascii", errors="ignore").decode("ascii")

    if cleaned != key:
        logger.info("API key normalized: original length=%d, cleaned length=%d", len(key), len(cleaned))

    return cleaned


def mask_api_key(value: str | None) -> str:
    key = normalize_api_key(value)
    if not key:
        return "<empty>"
    if len(key) <= 8:
        return f"{key[:2]}***"
    return f"{key[:4]}***{key[-4:]}"
