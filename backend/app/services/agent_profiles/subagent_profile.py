"""Deterministic runtime composition for specialist Agent prompts."""

from __future__ import annotations

from app.config import settings
from app.core.agent.prompt_policies import (
    build_subagent_clarification_protocol,
    build_subagent_execution_protocol,
    build_subagent_foundation_protocol,
)
from app.core.agent.prompts import PromptBlock, PromptManifest, compose_prompt


def build_subagent_runtime_prompt(name: str, domain_prompt: str) -> tuple[str, PromptManifest]:
    """Compose the final prompt that reaches the model, including shared policy."""
    selected = settings.agent_prompt_profile_version.strip().lower()
    profile_version = "baseline-v1-runtime" if selected in {"baseline", "baseline-v1", "v1"} else "v2-runtime"
    return compose_prompt(
        (
            PromptBlock(f"{name}.domain", "2.0", name, 10, domain_prompt),
            PromptBlock("platform.subagent.foundation", "2.0", "platform", 100, build_subagent_foundation_protocol()),
            PromptBlock("platform.subagent.execution", "2.0", "platform", 110, build_subagent_execution_protocol()),
            PromptBlock(
                "platform.subagent.clarification", "2.0", "platform", 120, build_subagent_clarification_protocol()
            ),
        ),
        profile_version=profile_version,
    )
