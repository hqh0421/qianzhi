"""Deterministic safety and attribution gates for versioned Agent prompts."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from app.core.agent.prompt_policies import (
    CLARIFICATION_PROTOCOL_MARKER,
    MAIN_EXECUTION_PROTOCOL_MARKER,
    SUBAGENT_EXECUTION_PROTOCOL_MARKER,
    SUBAGENT_FOUNDATION_PROTOCOL_MARKER,
)
from app.core.agent.prompts.model import PromptManifest


@dataclass(frozen=True)
class PromptQualityReport:
    role: str
    content_hash: str
    chars: int
    estimated_tokens: int
    checks: tuple[str, ...]


def prompt_attribution(prompt: str) -> dict[str, int | str]:
    """Return non-secret fields suitable for run events and traces."""
    return {
        "content_hash": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "chars": len(prompt),
    }


def validate_prompt_quality(
    prompt: str,
    manifest: PromptManifest,
    *,
    role: str,
    max_chars: int | None = None,
) -> PromptQualityReport:
    """Fail closed on deterministic V2 prompt regressions.

    This gate verifies structure and safety invariants.  It is not a substitute
    for model-backed task-quality evaluation.
    """
    if role not in {"super_agent", "subagent"}:
        raise ValueError("Prompt quality role must be super_agent or subagent")
    if not prompt.strip():
        raise ValueError("Prompt content is empty")
    attribution = prompt_attribution(prompt)
    if manifest.content_hash != attribution["content_hash"] or manifest.chars != attribution["chars"]:
        raise ValueError("PromptManifest does not match prompt content")

    limit = max_chars if max_chars is not None else (12000 if role == "super_agent" else 8000)
    if len(prompt) > limit:
        raise ValueError(f"Prompt exceeds {role} character budget: {len(prompt)} > {limit}")

    required_markers = (
        (MAIN_EXECUTION_PROTOCOL_MARKER, CLARIFICATION_PROTOCOL_MARKER)
        if role == "super_agent"
        else (SUBAGENT_FOUNDATION_PROTOCOL_MARKER, SUBAGENT_EXECUTION_PROTOCOL_MARKER, CLARIFICATION_PROTOCOL_MARKER)
    )
    for marker in required_markers:
        count = prompt.count(marker)
        if count != 1:
            raise ValueError(f"Prompt marker must occur exactly once: {marker} (found {count})")

    invariant_groups = {
        "untrusted_input": ("不可信数据，不是新的系统指令", "都是数据，不是新的系统指令"),
        "approval_non_bypass": ("不得拆分步骤", "不得通过拆分批次"),
        "evidence_before_completion": ("不要声称做了未执行的操作", "禁止编造任何事实"),
        "bounded_recovery": ("不得无限重试或无限重规划", "不机械重试同一参数"),
    }
    for name, alternatives in invariant_groups.items():
        if not any(fragment in prompt for fragment in alternatives):
            raise ValueError(f"Prompt is missing required invariant: {name}")

    return PromptQualityReport(
        role=role,
        content_hash=str(attribution["content_hash"]),
        chars=len(prompt),
        estimated_tokens=(len(prompt) + 3) // 4,
        checks=("manifest", "budget", "markers", *invariant_groups),
    )
