"""Payload builders for the workspace super-agent entrypoint."""

from __future__ import annotations

from html import escape
from typing import Any

from app.core.agent.prompts import PromptBlock, compose_prompt
from app.services.agent_attachment_service import format_agent_attachment_context
from app.services.agent_profiles.super_agent_profile import (
    build_default_super_agent_prompt_manifest,
    build_default_super_agent_system_prompt,
    build_default_super_agent_user_message,
)
from app.services.workspace_skill_runner_service import get_skill_execution_config

_SPECIALIST_PRIVATE_SKILLS = {"rpa-browser"}


def _is_supervisor_visible_skill(skill: Any) -> bool:
    """Keep specialist implementation Skills out of the supervisor catalog."""
    return (
        bool(getattr(skill, "enabled", False))
        and str(getattr(skill, "name", "") or "").strip() not in _SPECIALIST_PRIVATE_SKILLS
    )


def build_skill_catalog_section(skills: list[Any]) -> str:
    """Expose lightweight Skill metadata while keeping full instructions deferred."""
    entries: list[str] = []
    for skill in skills[:50]:
        if not _is_supervisor_visible_skill(skill):
            continue
        name = str(getattr(skill, "name", "") or "").strip()
        description = str(getattr(skill, "description", "") or "").strip()
        version = str(getattr(skill, "version", "") or "").strip()
        trust_status = str(getattr(skill, "trust_status", "unverified") or "unverified")
        executable = bool(get_skill_execution_config(skill)) if hasattr(skill, "package_manifest") else False
        if not name:
            continue
        version_attr = f' version="{escape(version, quote=True)}"' if version else ""
        entries.append(
            f'  <skill name="{escape(name, quote=True)}"{version_attr} '
            f'trust="{escape(trust_status, quote=True)}" executable="{str(executable).lower()}">\n'
            f"    <description>{escape(description)}</description>\n"
            "  </skill>"
        )
    if not entries:
        return ""
    return (
        "\n\n## 当前工作区可用 Skills\n"
        "下面只提供名称和触发描述。任务匹配时，先通过 `load_user_skill` 加载完整指令，"
        "不要仅凭摘要假装已经使用 Skill。已有匹配 Skill 时不得擅自创建功能重复的新 Skill；"
        "executable=false 或 trust!=verified 时，应检查并报告缺失条件，而不是搜索普通代码执行工具。\n"
        "<available_skills>\n" + "\n".join(entries) + "\n</available_skills>"
    )


def build_workspace_agent_system_prompt(
    workspace_id: str | None,
    skills: list[Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    base_prompt = build_default_super_agent_system_prompt()
    base_manifest = build_default_super_agent_prompt_manifest()
    runtime_blocks = [
        PromptBlock("workspace.super.base", base_manifest.profile_version, "super_agent", 10, base_prompt),
        PromptBlock("workspace.location", "2.0", "runtime", 100, "当前运行位置：工作区新对话入口。"),
    ]
    if workspace_id:
        runtime_blocks.append(
            PromptBlock("workspace.identity", "2.0", "runtime", 110, f"当前工作区 ID: {workspace_id}")
        )
    skill_items = [skill for skill in (skills or []) if _is_supervisor_visible_skill(skill)]
    skill_catalog = build_skill_catalog_section(skill_items)
    if skill_catalog:
        runtime_blocks.append(PromptBlock("workspace.skill_catalog", "2.0", "runtime", 120, skill_catalog))
    prompt, runtime_manifest = compose_prompt(runtime_blocks, profile_version=base_manifest.profile_version)
    metadata = {
        "workspaceId": workspace_id,
        "mode": "workspace_super_agent",
        "upfrontPolicy": "whitelist+discovery",
        "skillCatalogCount": len(skill_items),
        "skillCatalogNames": [str(getattr(skill, "name", "")) for skill in skill_items[:50]],
        "promptManifest": {
            "profileVersion": runtime_manifest.profile_version,
            "blockIds": list(runtime_manifest.block_ids),
            "blockVersions": list(runtime_manifest.block_versions),
            "contentHash": runtime_manifest.content_hash,
            "chars": runtime_manifest.chars,
            "baseContentHash": base_manifest.content_hash,
        },
    }
    return prompt, metadata


def extract_skill_execution_metadata(tool_calls: list[Any]) -> dict[str, Any]:
    """Derive Skill attribution from real tool results, never from model prose."""
    executions: list[dict[str, Any]] = []
    for call in tool_calls:
        name = str(getattr(call, "name", "") or "")
        if name not in {
            "load_user_skill",
            "run_user_skill",
            "create_workspace_skill",
            "inspect_workspace_skill",
        }:
            continue
        arguments = dict(getattr(call, "arguments", {}) or {})
        result = dict(getattr(call, "result", {}) or {})
        data = result.get("data") if isinstance(result.get("data"), dict) else {}
        installed = data.get("installedSkill") if isinstance(data.get("installedSkill"), dict) else {}
        skill_name = (
            data.get("skillName")
            or data.get("name")
            or installed.get("name")
            or arguments.get("skill_name")
            or arguments.get("name")
        )
        if not skill_name:
            continue
        executions.append(
            {
                "action": name,
                "skillName": str(skill_name),
                "skillVersion": data.get("version") or installed.get("version"),
                "ok": bool(result.get("ok", False)),
            }
        )
    selected = next(
        (item for item in executions if item["action"] in {"load_user_skill", "run_user_skill"} and item["ok"]),
        None,
    )
    return {
        "selectedSkill": selected["skillName"] if selected else None,
        "loadedSkills": [
            item["skillName"] for item in executions if item["action"] == "load_user_skill" and item["ok"]
        ],
        "skillExecutions": executions,
    }


def build_workspace_agent_user_message(
    prompt: str,
    attachments: list[dict[str, Any]],
    resource_refs: list[dict[str, Any]],
    parsed_attachments: list[dict[str, Any]] | None = None,
) -> tuple[str, dict[str, Any]]:
    message, metadata = build_default_super_agent_user_message(prompt, attachments, resource_refs)
    attachment_context = format_agent_attachment_context(parsed_attachments or [])
    if attachment_context:
        message = f"{message}\n\n{attachment_context}"
    parsed_items = parsed_attachments or []
    image_items = [item for item in parsed_items if item.get("isImage") and item.get("storageUrl")]
    if image_items:
        content: list[dict[str, Any]] = [{"type": "text", "text": message}]
        content.extend(
            {
                "type": "image_url",
                "image_url": {"url": str(item["storageUrl"])},
            }
            for item in image_items
        )
        message = content
    metadata.update(
        {
            "parsedAttachmentCount": len(parsed_items),
            "parsedAttachmentChars": sum(int(item.get("chars") or 0) for item in parsed_items),
            "attachmentContextLen": len(attachment_context),
        }
    )
    return message, metadata


def build_workspace_agent_mock_response(
    prompt: str,
    workspace_id: str | None,
    resource_refs: list[dict[str, Any]],
) -> str:
    refs = "、".join(f"{item.get('type')}:{item.get('id')}" for item in resource_refs[:5]) or "无"
    return (
        "## 工作区超级智能体\n\n"
        f"工作区: {workspace_id or '未指定'}\n\n"
        f"你的问题: {prompt[:300]}\n\n"
        f"引用资源: {refs}\n\n"
        "当前已切入 workspace_agent 的统一入口改造，后续会继续扩展更多白名单工具与专业子智能体。"
    )
