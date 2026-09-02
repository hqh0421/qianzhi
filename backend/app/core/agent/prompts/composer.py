"""Deterministic prompt composition and profile selection."""

from __future__ import annotations

import hashlib

from app.config import settings
from app.core.agent.prompts.model import PromptBlock, PromptManifest


def compose_prompt(
    blocks: list[PromptBlock] | tuple[PromptBlock, ...],
    *,
    profile_version: str,
) -> tuple[str, PromptManifest]:
    ordered = sorted(blocks, key=lambda block: (block.priority, block.id))
    seen: set[str] = set()
    unique: list[PromptBlock] = []
    for block in ordered:
        if block.id in seen:
            raise ValueError(f"PromptBlock id 重复: {block.id}")
        if not block.content.strip():
            raise ValueError(f"PromptBlock 内容为空: {block.id}")
        seen.add(block.id)
        unique.append(block)
    content = "\n\n".join(block.content.strip() for block in unique)
    manifest = PromptManifest(
        profile_version=profile_version,
        block_ids=tuple(block.id for block in unique),
        block_versions=tuple(block.version for block in unique),
        content_hash=hashlib.sha256(content.encode("utf-8")).hexdigest(),
        chars=len(content),
    )
    return content, manifest


def select_prompt_profile(*, baseline: str, v2: str) -> str:
    profile = settings.agent_prompt_profile_version.strip().lower()
    if profile in {"baseline", "baseline-v1", "v1"}:
        return baseline
    if profile in {"v2", "profile-v2"}:
        return v2
    raise ValueError("AGENT_PROMPT_PROFILE_VERSION 仅支持 baseline-v1 或 v2")
