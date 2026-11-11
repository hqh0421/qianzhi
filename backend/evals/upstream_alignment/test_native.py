"""Runs actual native adaptation in its optional dependency environment."""

import json
import os
from pathlib import Path

from common import cases
from compare import ROOT, child


def test_native_adapter_matches_seven_cases():
    scripts = Path("Scripts/python.exe") if os.name == "nt" else Path("bin/python")
    result = child(ROOT / ".venv" / scripts, "native.py")
    (ROOT / "native-report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    expected = {case["id"]: case for case in cases()}
    for row in result["cases"]:
        if row["id"] == "deepagent_files":
            assert row["status"] == "unsupported"
        else:
            assert row["status"] == "observed", row
            assert row["observation"] == expected[row["id"]]["expected"], row


def test_native_authorization_and_failure_boundaries():
    scripts = Path("Scripts/python.exe") if os.name == "nt" else Path("bin/python")
    result = child(ROOT / ".venv" / scripts, "native_safety.py")
    (ROOT / "native-safety-report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    assert len(result["cases"]) == 10
    assert all(row["status"] == "passed" for row in result["cases"]), result
