"""引擎对齐 H04（v3.0）：Skills 标准来源单一、可校验、版本与执行关联。

* **来源单一**：内置 Skill 打包（``BuiltinSkillService._build_package``）与
  工作区导入两条来源共用 ``parse_skill_package`` 唯一解析入口——schema 校验
  不允许多套实现漂移；
* **可校验**：SKILL.md frontmatter 校验在单点拒绝坏包（非 YAML/缺 name/坏 zip）；
* **版本与执行关联**：运行记录显式携带 skill_id + skill_version，执行可追溯。
"""

from __future__ import annotations

import tempfile
import zipfile
from io import BytesIO
from pathlib import Path

import pytest

from app.services.builtin_skill_service import BuiltinSkillDefinition, BuiltinSkillService
from app.services.workspace_skill_import_service import (
    SkillImportError,
    parse_skill_package,
)

VALID_SKILL_MD = """---
name: demo-skill
description: 演示技能
---

# Demo

正文。
"""


def _zip_bytes(skill_md: str = VALID_SKILL_MD, extra: dict[str, str] | None = None) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("demo-skill/SKILL.md", skill_md)
        for name, content in (extra or {}).items():
            archive.writestr(f"demo-skill/{name}", content)
    return buffer.getvalue()


class TestSingleParseEntry:
    def test_builtin_packaging_uses_single_parser_and_checks_identity(self, monkeypatch):
        """内置来源：打包经唯一解析入口，且 key ↔ SKILL.md name 一致性在单点校验。"""
        calls: list[str] = []
        original = parse_skill_package

        def _spy(content: bytes, *, filename: str = "skill.zip", source_path: str = ""):
            calls.append(filename)
            return original(content, filename=filename, source_path=source_path)

        monkeypatch.setattr(
            "app.services.builtin_skill_service.parse_skill_package", _spy
        )
        definition = BuiltinSkillDefinition(
            key="demo-skill", path="demo-skill", version="1.0.0",
            enabled_by_default=True, execution=None,
        )
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "demo-skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text(VALID_SKILL_MD, encoding="utf-8")
            service = BuiltinSkillService(None, catalog_root=Path(tmp))
            package = service._build_package(definition)
            assert package.name == "demo-skill"
        assert calls, "内置打包必须经 parse_skill_package 单点"

        # key ↔ name 不一致在单点被拒（内置来源的 extra 校验）：SKILL.md 声明
        # 的 name（other-skill）与目录 key（demo-skill）不一致
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "demo-skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text(
                VALID_SKILL_MD.replace("name: demo-skill", "name: other-skill"),
                encoding="utf-8",
            )
            definition = BuiltinSkillDefinition(
                key="demo-skill", path="demo-skill", version="1.0.0",
                enabled_by_default=True, execution=None,
            )
            service = BuiltinSkillService(None, catalog_root=Path(tmp))
            with pytest.raises(ValueError, match="不一致"):
                service._build_package(definition)

    def test_import_source_uses_the_same_parser(self):
        """导入来源：同一 parse_skill_package 入口产出 name/description。"""
        package = parse_skill_package(_zip_bytes(), filename="demo-skill.zip")
        assert package.name == "demo-skill"
        assert package.description == "演示技能"

    def test_invalid_frontmatter_rejected_at_single_gate(self):
        """可校验：坏 frontmatter 在唯一入口被拒（不落库、不进运行面）。"""
        bad = _zip_bytes("这不是 YAML：[[[")
        with pytest.raises(SkillImportError) as info:
            parse_skill_package(bad)
        assert info.value.code in ("invalid_frontmatter", "missing_name")

    def test_bad_package_rejected_with_stable_code(self):
        """可校验：坏包在唯一入口被拒，错误码稳定（missing_name——非 zip 内容
        解析不出 SKILL.md frontmatter name）。"""
        with pytest.raises(SkillImportError) as info:
            parse_skill_package(b"not a zip")
        assert info.value.code == "missing_name"


class TestVersionExecutionLinkage:
    def test_run_record_carries_skill_version(self):
        """版本与真实执行关联：运行记录显式携带 skill_id + skill_version。"""
        from app.models.workspace_skill_run import WorkspaceSkillRun

        run = WorkspaceSkillRun(
            id="r-1", workspace_id="ws-1", skill_id="s-1", skill_version="1.2.0"
        )
        assert run.skill_id == "s-1"
        assert run.skill_version == "1.2.0", "执行可追溯到确切版本"
