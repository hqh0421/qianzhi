#!/usr/bin/env python3
"""Create, validate, and package a portable Qianzhi Agent Skill."""

from __future__ import annotations

import json
import os
import re
import sys
import zipfile
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import Any

import yaml
from init_skill import MAX_SKILL_NAME_LENGTH, normalize_skill_name

MAX_FILES = 100
MAX_FILE_BYTES = 1024 * 1024
MAX_TOTAL_BYTES = 4 * 1024 * 1024
RESERVED_PATHS = {"skill.md", "agents/openai.yaml"}


def _fail(message: str) -> None:
    raise ValueError(message)


def _required_text(payload: dict[str, Any], key: str) -> str:
    value = str(payload.get(key) or "").strip()
    if not value:
        _fail(f"{key} is required")
    return value


def _safe_path(raw_path: str) -> str:
    if not raw_path or "\x00" in raw_path or "\\" in raw_path:
        _fail(f"unsafe file path: {raw_path!r}")
    path = PurePosixPath(raw_path)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        _fail(f"unsafe file path: {raw_path!r}")
    normalized = path.as_posix()
    if normalized.casefold() in RESERVED_PATHS:
        _fail(f"file path is managed by skill-creator: {normalized}")
    return normalized


def _collect_files(payload: dict[str, Any]) -> dict[str, bytes]:
    raw_files = payload.get("files") or []
    if not isinstance(raw_files, list):
        _fail("files must be an array")
    if len(raw_files) > MAX_FILES:
        _fail(f"files exceeds the {MAX_FILES}-file limit")

    files: dict[str, bytes] = {}
    total_bytes = 0
    for index, item in enumerate(raw_files):
        if not isinstance(item, dict):
            _fail(f"files[{index}] must be an object")
        path = _safe_path(str(item.get("path") or "").strip())
        if path in files:
            _fail(f"duplicate file path: {path}")
        content = str(item.get("content") or "").encode("utf-8")
        if len(content) > MAX_FILE_BYTES:
            _fail(f"file exceeds the {MAX_FILE_BYTES}-byte limit: {path}")
        total_bytes += len(content)
        if total_bytes > MAX_TOTAL_BYTES:
            _fail(f"files exceed the {MAX_TOTAL_BYTES}-byte total limit")
        files[path] = content
    return files


def _execution_metadata(payload: dict[str, Any], files: dict[str, bytes]) -> dict[str, Any] | None:
    raw = payload.get("execution")
    if raw in (None, {}):
        return None
    if not isinstance(raw, dict):
        _fail("execution must be an object")
    runtime = str(raw.get("runtime") or "").strip().lower()
    entrypoint = _safe_path(str(raw.get("entrypoint") or "").strip())
    if runtime != "python":
        _fail("execution.runtime must be python")
    if not entrypoint.endswith(".py") or entrypoint not in files:
        _fail("execution.entrypoint must reference a provided Python file")
    try:
        timeout = int(raw.get("timeoutSeconds") or 60)
    except (TypeError, ValueError):
        _fail("execution.timeoutSeconds must be an integer")
    if not 1 <= timeout <= 300:
        _fail("execution.timeoutSeconds must be between 1 and 300")
    return {"runtime": runtime, "entrypoint": entrypoint, "timeoutSeconds": timeout}


def _yaml_quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _openai_yaml(name: str, payload: dict[str, Any]) -> bytes:
    display_name = str(payload.get("display_name") or " ".join(part.capitalize() for part in name.split("-"))).strip()
    short_description = str(
        payload.get("short_description") or "Create and run this reusable Agent Skill workflow"
    ).strip()
    default_prompt = str(payload.get("default_prompt") or f"Use ${name} to complete this task.").strip()
    lines = [
        "interface:",
        f"  display_name: {_yaml_quote(display_name)}",
        f"  short_description: {_yaml_quote(short_description)}",
        f"  default_prompt: {_yaml_quote(default_prompt)}",
    ]
    return ("\n".join(lines) + "\n").encode("utf-8")


def _build_zip(files: dict[str, bytes], output_path: Path) -> None:
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for relative, content in sorted(files.items()):
            info = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, content)


def create_skill(payload: dict[str, Any], output_dir: Path) -> Path:
    raw_name = _required_text(payload, "name")
    name = normalize_skill_name(raw_name)
    if not name or len(name) > MAX_SKILL_NAME_LENGTH or not re.fullmatch(r"[a-z0-9-]+", name):
        _fail("name must normalize to lowercase hyphen-case and be at most 64 characters")
    description = _required_text(payload, "description")
    if len(description) > 1024 or "<" in description or ">" in description:
        _fail("description must be at most 1024 characters and cannot contain angle brackets")
    instructions = _required_text(payload, "instructions")
    files = _collect_files(payload)
    execution = _execution_metadata(payload, files)

    output_dir.mkdir(parents=True, exist_ok=True)
    frontmatter: dict[str, Any] = {"name": name, "description": description}
    if execution:
        frontmatter["execution"] = execution
    skill_md = (
        f"---\n{yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip()}"
        f"\n---\n\n{instructions.rstrip()}\n"
    )
    package_files = {
        "SKILL.md": skill_md.encode("utf-8"),
        "agents/openai.yaml": _openai_yaml(name, payload),
        **files,
    }
    output_path = output_dir / f"{name}.zip"
    _build_zip(package_files, output_path)

    # Re-open the result before returning so a truncated or invalid artifact is
    # rejected inside the runner instead of being persisted to MinIO.
    with output_path.open("rb") as package_file:
        package_buffer = BytesIO(package_file.read())
    if not zipfile.is_zipfile(package_buffer):
        _fail("generated package is not a valid ZIP archive")
    return output_path


def main() -> int:
    try:
        input_path = Path(os.environ["QIANZHI_SKILL_INPUT"])
        output_dir = Path(os.environ["QIANZHI_SKILL_OUTPUT_DIR"])
        payload = json.loads(input_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            _fail("input must be a JSON object")
        artifact = create_skill(payload, output_dir)
        print(json.dumps({"ok": True, "artifact": artifact.name}, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(f"Skill 创建失败: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
