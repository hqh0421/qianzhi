"""Run each dependency environment separately and retain all unsupported/error cases."""

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from common import cases

ROOT = Path(__file__).resolve().parent
KNOWN_GAPS = {"model_short_circuit", "checkpoint_history", "deepagent_files"}


def compare_case(case, upstream, local):
    if upstream.get("status") != "observed" or upstream.get("observation") != case["expected"]:
        status = "baseline_error"
    elif local.get("status") == "unsupported":
        status = "unsupported"
    elif local.get("status") != "observed":
        status = "error"
    elif local["observation"] != upstream["observation"]:
        status = "different"
    else:
        status = "aligned"
    return {"id": case["id"], "capability": case["capability"], "status": status,
            "expected": case["expected"], "upstream": upstream, "qianzhi": local}


def child(python, script):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", LANGSMITH_TRACING="false",
               LANGCHAIN_TRACING_V2="false", LANGCHAIN_TRACING="false", LANGSMITH_API_KEY="")
    completed = subprocess.run([str(python), str(ROOT / script)], cwd=ROOT.parents[1], env=env,
                               capture_output=True, encoding="utf-8", timeout=120)
    if completed.returncode:
        raise RuntimeError(f"{script} exited {completed.returncode}: {completed.stderr[-4000:]}")
    return json.loads(completed.stdout.strip().splitlines()[-1])


def build_report():
    scripts = Path("Scripts/python.exe") if os.name == "nt" else Path("bin/python")
    upstream = child(ROOT / ".venv" / scripts, "upstream.py")
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    locked = {package["name"]: package["version"] for package in lock["package"]}
    for name, version in upstream["installed_packages"].items():
        if locked.get(name) != version:
            raise RuntimeError(f"Installed package differs from lock: {name}=={version}")
    for name in ("langchain", "langgraph", "deepagents"):
        if upstream["packages"][name] != locked[name]:
            raise RuntimeError(f"Baseline package differs from lock: {name}")
    local = child(ROOT.parents[1] / ".venv" / scripts, "qianzhi.py")
    native = child(ROOT / ".venv" / scripts, "native.py")
    upstream_cases = {row["id"]: row for row in upstream["cases"]}
    local_cases = {row["id"]: row for row in local["cases"]}
    rows = [compare_case(case, upstream_cases[case["id"]], local_cases[case["id"]]) for case in cases()]
    native_cases = {row["id"]: row for row in native["cases"]}
    native_rows = [compare_case(case, upstream_cases[case["id"]], native_cases[case["id"]]) for case in cases()]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": "8 deterministic offline behaviors; in-memory storage; not production or ecosystem coverage",
        "environment": {"platform": platform.platform(), "driver_python": platform.python_version(),
                        "upstream_packages": upstream["packages"],
                        "installed_upstream_packages": upstream["installed_packages"],
                        "installed_versions_match_lock": True},
        "sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in (
            "uv.lock", "cases.json", "common.py", "upstream.py", "qianzhi.py", "compare.py",
            "native.py", "native_safety.py",
        )},
        "qianzhi_source_sha256": {
            str(path.relative_to(ROOT.parents[1])).replace("\\", "/"): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted((ROOT.parents[1] / "app/core/agent").rglob("*.py"))
        },
        "summary": {status: sum(row["status"] == status for row in rows) for status in (
            "aligned", "unsupported", "different", "error", "baseline_error",
        )},
        "cases": rows,
        "native_summary": {status: sum(row["status"] == status for row in native_rows) for status in (
            "aligned", "unsupported", "different", "error", "baseline_error",
        )},
        "native_cases": native_rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "latest-report.json")
    parser.add_argument("--engine", choices=("legacy", "native"), default="legacy")
    args = parser.parse_args()
    report = build_report()
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rows = report["cases"] if args.engine == "legacy" else report["native_cases"]
    print(json.dumps(report["summary"] if args.engine == "legacy" else report["native_summary"]))
    return 0 if all(row["status"] == "aligned" for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
