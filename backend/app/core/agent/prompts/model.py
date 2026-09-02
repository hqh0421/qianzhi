"""Typed prompt blocks and manifests."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PromptBlock:
    id: str
    version: str
    owner: str
    priority: int
    content: str


@dataclass(frozen=True)
class PromptManifest:
    profile_version: str
    block_ids: tuple[str, ...]
    block_versions: tuple[str, ...]
    content_hash: str
    chars: int
