from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def render_value(value: Any, payload: dict[str, Any]) -> Any:
    if isinstance(value, str):
        rendered = value
        for key, item in payload.items():
            rendered = rendered.replace(f"{{{{{key}}}}}", "" if item is None else str(item))
        return rendered
    if isinstance(value, list):
        return [render_value(item, payload) for item in value]
    if isinstance(value, dict):
        return {str(key): render_value(item, payload) for key, item in value.items()}
    return value


def first_non_empty(payload: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = payload.get(key)
        if value not in (None, ""):
            return value
    return None


def parse_json_like(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return value
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return value


def workspace_root() -> Path:
    return Path(__file__).resolve().parents[6]


def resolve_workspace_file(file_path: str) -> Path:
    candidate = Path(file_path)
    if not candidate.is_absolute():
        candidate = workspace_root() / candidate
    resolved = candidate.resolve()
    root = workspace_root().resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"skill file path is outside workspace: {file_path}") from exc
    return resolved
