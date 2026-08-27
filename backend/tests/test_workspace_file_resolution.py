"""resolve_workspace_file 安全边界测试(2026-08-27 修复回归)。

对应 security-tests/v1/poc2_workspace_root_degeneration.py 与
poc4 攻击链 S3(skill filePath 任意文件读)。
"""

import pytest

from app.config import settings
from app.core.agent.dynamic_tools.executors.common import resolve_workspace_file, workspace_root


@pytest.fixture()
def files_root(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "workspace_files_root", str(tmp_path))
    return tmp_path


def test_unset_root_disables_feature(monkeypatch):
    monkeypatch.setattr(settings, "workspace_files_root", "")
    with pytest.raises(ValueError, match="WORKSPACE_FILES_ROOT"):
        resolve_workspace_file("notes.md")


def test_filesystem_root_rejected(monkeypatch, tmp_path):
    # tmp_path.parent.parent... 一路到盘符/ / 根
    root = tmp_path
    while root.parent != root:
        root = root.parent
    monkeypatch.setattr(settings, "workspace_files_root", str(root))
    with pytest.raises(ValueError, match="文件系统根目录"):
        workspace_root()


def test_relative_path_inside_root_ok(files_root):
    target = files_root / "ws1" / "skill.md"
    target.parent.mkdir(parents=True)
    target.write_text("ok", encoding="utf-8")
    resolved = resolve_workspace_file("skill.md", workspace_id="ws1")
    assert resolved == target.resolve()


def test_absolute_path_rejected(files_root):
    with pytest.raises(ValueError, match="relative"):
        resolve_workspace_file("/etc/passwd", workspace_id="ws1")


def test_dotdot_segment_rejected(files_root):
    with pytest.raises(ValueError, match=r"\.\."):
        resolve_workspace_file("../../backend/.env", workspace_id="ws1")


def test_escape_via_nested_dotdot_rejected(files_root):
    (files_root / "ws1").mkdir()
    with pytest.raises(ValueError):
        resolve_workspace_file("sub/../../../backend/.env", workspace_id="ws1")


def test_cross_workspace_escape_rejected(files_root):
    (files_root / "ws1").mkdir()
    (files_root / "ws2").mkdir()
    (files_root / "ws2" / "secret.md").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError):
        resolve_workspace_file("../ws2/secret.md", workspace_id="ws1")


def test_invalid_workspace_id_rejected(files_root):
    with pytest.raises(ValueError, match="workspace_id"):
        resolve_workspace_file("a.md", workspace_id="../evil")
