from dataclasses import replace

import pytest

from app.core.agent.agents import create_default_subagent_registry
from app.core.agent.prompts import prompt_attribution, validate_prompt_quality
from app.services.agent_profiles.super_agent_profile import V2_PROMPT_MANIFEST, V2_SYSTEM_PROMPT

SPECIALISTS = tuple(create_default_subagent_registry().list())


def test_super_agent_v2_prompt_passes_deterministic_quality_gate():
    report = validate_prompt_quality(V2_SYSTEM_PROMPT, V2_PROMPT_MANIFEST, role="super_agent")
    assert report.chars == len(V2_SYSTEM_PROMPT)
    assert report.estimated_tokens > 0
    assert set(report.checks) == {
        "manifest",
        "budget",
        "markers",
        "untrusted_input",
        "approval_non_bypass",
        "evidence_before_completion",
        "bounded_recovery",
    }


@pytest.mark.parametrize("definition", SPECIALISTS, ids=lambda definition: definition.name)
def test_every_builtin_v2_specialist_passes_same_quality_gate(definition):
    report = validate_prompt_quality(definition.system_prompt, definition.prompt_manifest, role="subagent")
    assert report.role == "subagent"
    assert report.content_hash == definition.prompt_manifest.content_hash
    assert definition.prompt_manifest.block_ids[-3:] == (
        "platform.subagent.foundation",
        "platform.subagent.execution",
        "platform.subagent.clarification",
    )


def test_gate_rejects_manifest_drift_duplicate_policy_and_budget_overflow():
    with pytest.raises(ValueError, match="Manifest"):
        validate_prompt_quality(
            V2_SYSTEM_PROMPT + "changed",
            V2_PROMPT_MANIFEST,
            role="super_agent",
        )
    duplicate = V2_SYSTEM_PROMPT + "\n" + "## 意图确认协议（强制）"
    duplicate_manifest = replace(
        V2_PROMPT_MANIFEST,
        content_hash=prompt_attribution(duplicate)["content_hash"],
        chars=len(duplicate),
    )
    with pytest.raises(ValueError, match="exactly once"):
        validate_prompt_quality(duplicate, duplicate_manifest, role="super_agent")
    with pytest.raises(ValueError, match="budget"):
        validate_prompt_quality(V2_SYSTEM_PROMPT, V2_PROMPT_MANIFEST, role="super_agent", max_chars=10)


def test_runtime_attribution_contains_no_prompt_body():
    attribution = prompt_attribution("secret prompt body")
    assert attribution == {"content_hash": attribution["content_hash"], "chars": 18}
    assert "secret prompt body" not in str(attribution)
