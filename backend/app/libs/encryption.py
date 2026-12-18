"""Encryption helpers for user-provided secrets persisted in the database."""

from __future__ import annotations

import base64
import hashlib
from typing import Any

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


_SAFE_PLAINTEXT_HEADER_NAMES = frozenset({"content-type", "accept", "accept-language", "user-agent"})
_SENSITIVE_DICT_KEY_MARKERS = ("secret", "token", "password", "key", "auth")


def _lookup_existing_value(existing: dict[str, Any] | None, key: str) -> Any:
    if not isinstance(existing, dict):
        return None
    if key in existing:
        return existing[key]
    lowered = key.lower()
    for existing_key, existing_val in existing.items():
        if str(existing_key).lower() == lowered:
            return existing_val
    return None


def _is_sensitive_dict_key(key: str) -> bool:
    lowered = str(key or "").lower()
    return any(marker in lowered for marker in _SENSITIVE_DICT_KEY_MARKERS)


def encrypt_header_map(
    headers: dict[str, Any] | None,
    *,
    existing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Encrypt non-safelisted header values and preserve existing secrets when masked."""
    if not isinstance(headers, dict):
        return {}
    encrypted: dict[str, Any] = {}
    for raw_key, raw_val in headers.items():
        key = str(raw_key)
        if not isinstance(raw_val, str):
            encrypted[key] = raw_val
            continue
        if key.lower() in _SAFE_PLAINTEXT_HEADER_NAMES:
            encrypted[key] = raw_val
            continue
        if is_masked_secret(raw_val):
            prev = _lookup_existing_value(existing, key)
            encrypted[key] = prev if isinstance(prev, str) and prev else raw_val
            continue
        encrypted[key] = encrypt_secret(raw_val)
    return encrypted


def decrypt_header_map(headers: dict[str, Any] | None) -> dict[str, Any]:
    """Decrypt encrypted header values while preserving legacy plaintext rows."""
    if not isinstance(headers, dict):
        return {}
    decrypted: dict[str, Any] = {}
    for raw_key, raw_val in headers.items():
        key = str(raw_key)
        if isinstance(raw_val, str) and raw_val.startswith(ENCRYPTED_VALUE_PREFIX):
            decrypted[key] = decrypt_secret(raw_val)
        else:
            decrypted[key] = raw_val
    return decrypted


def mask_header_map(headers: dict[str, Any] | None) -> dict[str, Any]:
    """Mask non-safelisted header values before returning over HTTP APIs."""
    if not isinstance(headers, dict):
        return {}
    masked: dict[str, Any] = {}
    for raw_key, raw_val in headers.items():
        key = str(raw_key)
        if key.lower() in _SAFE_PLAINTEXT_HEADER_NAMES:
            masked[key] = raw_val
        elif isinstance(raw_val, str):
            masked[key] = mask_secret(raw_val) if raw_val else ""
        else:
            masked[key] = MASKED_VALUE_PREFIX if raw_val else raw_val
    return masked


def encrypt_secret_dict(
    data: dict[str, Any] | None,
    *,
    existing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Encrypt secret-like fields in a shallow config/auth dict."""
    if not isinstance(data, dict):
        return {}
    encrypted: dict[str, Any] = {}
    for raw_key, raw_val in data.items():
        key = str(raw_key)
        if isinstance(raw_val, str) and _is_sensitive_dict_key(key):
            if is_masked_secret(raw_val):
                prev = _lookup_existing_value(existing, key)
                encrypted[key] = prev if isinstance(prev, str) and prev else raw_val
            else:
                encrypted[key] = encrypt_secret(raw_val)
        else:
            encrypted[key] = raw_val
    return encrypted


def decrypt_secret_dict(data: dict[str, Any] | None) -> dict[str, Any]:
    """Decrypt enc:v1: values in a shallow config/auth dict."""
    if not isinstance(data, dict):
        return {}
    decrypted: dict[str, Any] = {}
    for raw_key, raw_val in data.items():
        key = str(raw_key)
        if isinstance(raw_val, str) and raw_val.startswith(ENCRYPTED_VALUE_PREFIX):
            decrypted[key] = decrypt_secret(raw_val)
        else:
            decrypted[key] = raw_val
    return decrypted


def mask_secret_dict(data: dict[str, Any] | None) -> dict[str, Any]:
    """Mask secret-like fields in a shallow config/auth dict for API responses."""
    if not isinstance(data, dict):
        return {}
    masked: dict[str, Any] = {}
    for raw_key, raw_val in data.items():
        key = str(raw_key)
        if _is_sensitive_dict_key(key):
            if isinstance(raw_val, str):
                masked[key] = mask_secret(raw_val) if raw_val else ""
            else:
                masked[key] = MASKED_VALUE_PREFIX if raw_val else raw_val
        else:
            masked[key] = raw_val
    return masked
