"""Normalize workflow-configured tool payloads to a tool's public JSON schema."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel


def _key_fingerprint(value: object) -> str:
    """Make ``bodyText``, ``Bodytext`` and ``body_text`` comparable."""
    return re.sub(r"[^a-z0-9]", "", str(value).casefold())


def _array_value(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("["):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, list):
                    return parsed
            except (TypeError, ValueError):
                pass
        # A variable reference is one runtime value, not a comma-separated
        # literal.  Plain text supports the familiar comma/newline list form.
        if "{{" in text:
            return [value]
        values = [item.strip() for item in re.split(r"[,;\r\n]+", text) if item.strip()]
        return values or [value]
    return [value]


def normalize_payload_for_input_model(
    payload: dict[str, Any],
    input_model: type[BaseModel],
) -> dict[str, Any]:
    """Return schema-keyed input while preserving unknown keys for registry filtering.

    Workflow authors see translated labels, while action schemas use exact API
    keys.  This accepts harmless display-key variations and makes scalar values
    usable for schema-declared arrays (for example Gmail's ``to`` field).
    """
    if not isinstance(payload, dict):
        return {}

    schema = input_model.model_json_schema(by_alias=True)
    properties = schema.get("properties") if isinstance(schema, dict) else {}
    if not isinstance(properties, dict):
        return dict(payload)

    canonical_by_fingerprint = {
        _key_fingerprint(key): str(key)
        for key in properties
    }
    normalized: dict[str, Any] = {}
    for key, value in payload.items():
        canonical = canonical_by_fingerprint.get(_key_fingerprint(key), str(key))
        normalized[canonical] = value

    for key, definition in properties.items():
        if key not in normalized or not isinstance(definition, dict):
            continue
        if definition.get("type") == "array":
            normalized[key] = _array_value(normalized[key])

    return normalized
