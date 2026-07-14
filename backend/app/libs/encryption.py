"""Encryption helpers for user-provided secrets persisted in the database."""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings

ENCRYPTED_VALUE_PREFIX = "enc:v1:"
MASKED_VALUE_PREFIX = "••••"


def _fernet() -> Fernet | None:
    """Build a Fernet instance from API_ENCRYPTION_KEY when configured.

    A passphrase is accepted as well as a Fernet key, so local deployments do
    not need to generate a key in a specific format.
    """
    configured_key = (settings.api_encryption_key or "").strip()
    if not configured_key:
        return None
    try:
        return Fernet(configured_key.encode("utf-8"))
    except (ValueError, TypeError):
        derived = base64.urlsafe_b64encode(hashlib.sha256(configured_key.encode("utf-8")).digest())
        return Fernet(derived)


def encrypt_secret(value: str | None) -> str:
    """Encrypt a secret for storage; development without a key stays compatible."""
    normalized = (value or "").strip()
    if not normalized or normalized.startswith(ENCRYPTED_VALUE_PREFIX):
        return normalized
    fernet = _fernet()
    if not fernet:
        return normalized
    return ENCRYPTED_VALUE_PREFIX + fernet.encrypt(normalized.encode("utf-8")).decode("utf-8")


def decrypt_secret(value: str | None) -> str:
    """Decrypt a stored secret, while retaining compatibility with legacy rows."""
    stored = value or ""
    if not stored.startswith(ENCRYPTED_VALUE_PREFIX):
        return stored
    fernet = _fernet()
    if not fernet:
        raise ValueError("该密钥已加密，但服务未配置 API_ENCRYPTION_KEY")
    try:
        return fernet.decrypt(stored[len(ENCRYPTED_VALUE_PREFIX):].encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("API_ENCRYPTION_KEY 无法解密已保存的密钥") from exc


def mask_secret(value: str | None) -> str:
    """Return an opaque UI value without exposing secret length or content."""
    return MASKED_VALUE_PREFIX if value else ""


def is_masked_secret(value: str | None) -> bool:
    return (value or "").strip() == MASKED_VALUE_PREFIX
