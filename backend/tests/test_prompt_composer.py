from app.config import settings
from app.core.agent.prompts import PromptBlock, compose_prompt, select_prompt_profile
from app.services.agent_profiles.super_agent_profile import (
    BASELINE_SYSTEM_PROMPT,
    V2_PROMPT_MANIFEST,
    V2_SYSTEM_PROMPT,
    build_default_super_agent_prompt_manifest,
    build_default_super_agent_system_prompt,
)


def test_compose_prompt_orders_blocks_and_builds_stable_manifest():
    blocks = (
        PromptBlock("domain.output", "2.0", "domain", 30, "输出"),
        PromptBlock("domain.identity", "2.0", "domain", 10, "身份"),
        PromptBlock("domain.workflow", "2.1", "domain", 20, "流程"),
    )

    prompt, manifest = compose_prompt(blocks, profile_version="v2")

    assert prompt == "身份\n\n流程\n\n输出"
    assert manifest.block_ids == ("domain.identity", "domain.workflow", "domain.output")
    assert manifest.block_versions == ("2.0", "2.1", "2.0")
    assert len(manifest.content_hash) == 64
    assert manifest.chars == len(prompt)


def test_compose_prompt_rejects_duplicate_block_ids():
    blocks = (
        PromptBlock("same", "1", "a", 10, "A"),
        PromptBlock("same", "2", "b", 20, "B"),
    )

    try:
        compose_prompt(blocks, profile_version="v2")
    except ValueError as error:
        assert "PromptBlock id 重复" in str(error)
    else:
        raise AssertionError("duplicate PromptBlock id must fail")


def test_select_prompt_profile_supports_replayable_baseline(monkeypatch):
    monkeypatch.setattr(settings, "agent_prompt_profile_version", "baseline-v1")
    assert select_prompt_profile(baseline="old", v2="new") == "old"

    monkeypatch.setattr(settings, "agent_prompt_profile_version", "v2")
    assert select_prompt_profile(baseline="old", v2="new") == "new"


def test_super_agent_v2_uses_versioned_prompt_blocks(monkeypatch):
    monkeypatch.setattr(settings, "agent_prompt_profile_version", "v2")

    assert build_default_super_agent_system_prompt() == V2_SYSTEM_PROMPT
    assert V2_PROMPT_MANIFEST.profile_version == "v2"
    assert V2_PROMPT_MANIFEST.block_ids == (
        "super.identity",
        "super.execution",
        "super.routing",
        "super.delegation",
        "super.dynamic_tools",
        "super.safety",
        "super.recovery",
        "super.output",
    )
    assert build_default_super_agent_prompt_manifest() == V2_PROMPT_MANIFEST


def test_super_agent_baseline_remains_replayable(monkeypatch):
    monkeypatch.setattr(settings, "agent_prompt_profile_version", "baseline-v1")

    assert build_default_super_agent_system_prompt() == BASELINE_SYSTEM_PROMPT
    manifest = build_default_super_agent_prompt_manifest()
    assert manifest.profile_version == "baseline-v1"
    assert manifest.block_ids == ("super.baseline",)
