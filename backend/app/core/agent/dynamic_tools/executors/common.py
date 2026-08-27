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
    """工作区文件根目录。

    安全修复(2026-08-27): 历史实现用 ``Path(__file__).parents[6]`` 推导,
    在容器布局下退化为 ``/``,导致任意文件读(见 security-tests/v1/poc2)。
    现改由部署者通过 WORKSPACE_FILES_ROOT 显式配置;未配置即禁用该能力。
    """
    from app.config import settings

    raw = (settings.workspace_files_root or "").strip()
    if not raw:
        raise ValueError("工作区文件根目录未配置 (WORKSPACE_FILES_ROOT)，skill filePath 能力已禁用")
    root = Path(raw).expanduser().resolve()
    if root.parent == root:
        raise ValueError("WORKSPACE_FILES_ROOT 不能配置为文件系统根目录")
    return root


def resolve_workspace_file(file_path: str, workspace_id: str | None = None) -> Path:
    """把工作区内相对路径解析为绝对路径,并强制其位于工作区根内。

    - 拒绝绝对路径(历史实现会原样保留,直接读 /etc/passwd);
    - 拒绝 .. 段;
    - 提供 workspace_id 时,文件必须位于 <root>/<workspace_id>/ 内(多租户隔离)。
    """
    candidate_raw = (file_path or "").strip()
    if not candidate_raw:
        raise ValueError("skill file path is empty")
    candidate = Path(candidate_raw)
    # 兼容 Windows: "/etc/passwd" 这类无盘符路径 is_absolute() 为 False, 需按前缀拒绝。
    if candidate.is_absolute() or candidate_raw.startswith(("/", "\\")):
        raise ValueError(f"skill file path must be a relative path: {file_path}")
    if ".." in candidate.parts:
        raise ValueError(f"skill file path must not contain '..': {file_path}")

    root = workspace_root()
    base = root
    if workspace_id:
        ws_dir = Path(workspace_id)
        if len(ws_dir.parts) != 1 or ws_dir.parts[0] in ("..", ".", ""):
            raise ValueError(f"invalid workspace_id for file resolution: {workspace_id}")
        base = root / ws_dir

    resolved = (base / candidate).resolve()
    try:
        resolved.relative_to(base.resolve())
    except ValueError as exc:
        raise ValueError(f"skill file path is outside workspace: {file_path}") from exc
    return resolved
