"""Model auth helpers."""

from __future__ import annotations


def normalize_api_key(value: str | None) -> str:
    """Normalize user-entered API keys before building Authorization headers."""
    key = (value or "").strip().strip("\"'")
    if key.lower().startswith("bearer "):
        key = key[7:].strip()
    return key


def mask_api_key(value: str | None) -> str:
    key = normalize_api_key(value)
    if not key:
        return "<empty>"
    if len(key) <= 8:
        return f"{key[:2]}***"
    return f"{key[:4]}***{key[-4:]}"
