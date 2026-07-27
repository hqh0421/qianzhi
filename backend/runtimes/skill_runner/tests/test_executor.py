"""Skill Runner 执行边界回归测试。"""

from __future__ import annotations

import base64
import hashlib
import io
import zipfile
from pathlib import Path

import pytest

from qianzhi_skill_runner.config import RunnerSettings
from qianzhi_skill_runner.executor import SkillRunError, execute_skill
from qianzhi_skill_runner.models import SkillRunRequest


def _package(files: dict[str, bytes]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for path, content in files.items():
            archive.writestr(path, content)
    return output.getvalue()


def _request(package: bytes, *, entrypoint: str = "scripts/main.py") -> SkillRunRequest:
    return SkillRunRequest(
        runId="run123",
        workspaceId="ws123",
        skillId="skill123",
        skillName="document-generator",
        packageSha256=hashlib.sha256(package).hexdigest(),
        packageBase64=base64.b64encode(package).decode("ascii"),
        runtime="python",
        entrypoint=entrypoint,
        parameters={"title": "中文报告"},
        timeoutSeconds=10,
    )


def _settings() -> RunnerSettings:
    return RunnerSettings(temp_root=str(Path.cwd() / "tests" / "runtime-temp"))


def test_execute_skill_collects_only_output_artifacts() -> None:
    script = b"""
import json
import os
from pathlib import Path

payload = json.loads(Path(os.environ["QIANZHI_SKILL_INPUT"]).read_text(encoding="utf-8"))
output = Path(os.environ["QIANZHI_SKILL_OUTPUT_DIR"])
(output / "report.txt").write_text(payload["title"], encoding="utf-8")
Path("internal.txt").write_text("must not be returned", encoding="utf-8")
print("done")
"""
    package = _package({"SKILL.md": b"# document-generator", "scripts/main.py": script})

    result = execute_skill(_request(package), _settings())

    assert result.status == "succeeded"
    assert result.stdout.strip() == "done"
    assert [artifact.path for artifact in result.artifacts] == ["report.txt"]
    assert base64.b64decode(result.artifacts[0].content_base64).decode("utf-8") == "中文报告"


def test_execute_skill_rejects_path_traversal() -> None:
    package = _package({"../main.py": b"print('unsafe')"})

    with pytest.raises(SkillRunError, match="unsafe path"):
        execute_skill(_request(package, entrypoint="main.py"), _settings())


def test_execute_skill_rejects_hash_mismatch() -> None:
    package = _package({"scripts/main.py": b"print('ok')"})
    request = _request(package)
    request.package_sha256 = "0" * 64

    with pytest.raises(SkillRunError, match="SHA-256"):
        execute_skill(request, _settings())


def test_builtin_skill_creator_generates_installable_zip() -> None:
    skill_dir = Path(__file__).resolve().parents[3] / "builtin_skills" / "skill-creator"
    package = _package(
        {
            path.relative_to(skill_dir).as_posix(): path.read_bytes()
            for path in skill_dir.rglob("*")
            if path.is_file() and "__pycache__" not in path.parts and path.suffix not in {".pyc", ".pyo"}
        }
    )
    request = _request(package)
    request.skill_name = "skill-creator"
    request.parameters = {
        "name": "meeting-summary",
        "description": "Create a meeting summary from notes. Use for meeting minutes and action-item extraction.",
        "instructions": "# Meeting Summary\n\nSummarize decisions, owners, deadlines, and open risks.",
        "files": [
            {
                "path": "references/format.md",
                "content": "# Format\n\nUse Decisions, Actions, and Risks sections.",
            }
        ],
        "display_name": "Meeting Summary",
        "short_description": "Create structured meeting notes and action items",
    }

    result = execute_skill(request, _settings())

    assert result.status == "succeeded", result.stderr
    assert [artifact.path for artifact in result.artifacts] == ["meeting-summary.zip"]
    generated = base64.b64decode(result.artifacts[0].content_base64)
    with zipfile.ZipFile(io.BytesIO(generated)) as archive:
        assert set(archive.namelist()) == {
            "SKILL.md",
            "agents/openai.yaml",
            "references/format.md",
        }
        skill_md = archive.read("SKILL.md").decode("utf-8")
    assert "name: meeting-summary" in skill_md
    assert "Summarize decisions, owners, deadlines, and open risks." in skill_md
