"""Read-only offline engine comparison using explicit, isolated Python interpreters.

This driver never installs dependencies or changes application services. It consumes
existing synthetic cases and writes JSON to stdout. A strict gate cannot pass
with version drift, unsupported cases, or a missing AgentScope adapter.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import runpy
import socket
import subprocess
import sys
import threading
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT.parents[1]
from common import cases  # noqa: E402


def block_network():
    # asyncio uses an internal loopback socketpair on Windows. Permit only
    # that operation, not arbitrary loopback or outbound application calls.
    flag = threading.local()
    original = socket.socketpair

    def internal_pair(*args, **kwargs):
        flag.socketpair = True
        try:
            return original(*args, **kwargs)
        finally:
            flag.socketpair = False

    socket.socketpair = internal_pair

    def audit(event, args):
        if event in {
            "socket.connect", "socket.sendto", "socket.getaddrinfo",
            "socket.gethostbyname", "socket.gethostbyname_ex",
        } and not getattr(flag, "socketpair", False):
            raise RuntimeError("offline engine comparison: network blocked")

    sys.addaudithook(audit)


async def upstream_extra():
    from upstream import ScriptedModel
    from langchain.agents import create_agent
    from langchain_core.messages import AIMessageChunk
    from langchain_core.outputs import ChatGenerationChunk
    from langchain_core.tools import tool
    from langgraph.checkpoint.memory import InMemorySaver

    class Once(ScriptedModel):
        failed: bool = False

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            if any(m.type == "tool" for m in messages) and not self.failed:
                self.failed = True
                raise RuntimeError("synthetic transient")
            return super()._generate(messages, stop, run_manager, **kwargs)

    class Streaming(ScriptedModel):
        def _stream(self, messages, stop=None, run_manager=None, **kwargs):
            for text in ("收敛", "完成"):
                yield ChatGenerationChunk(message=AIMessageChunk(content=text))

    async def retry():
        executions = []

        @tool
        async def custom_action(value: str) -> str:
            """Return and record the exact synthetic input."""
            executions.append(value)
            return value

        agent = create_agent(
            model=Once(case={"kind": "tools", "values": ["original"]}),
            tools=[custom_action], checkpointer=InMemorySaver(),
        )
        cfg = {"configurable": {"thread_id": "p0-failure"}, "recursion_limit": 30}
        failed = False
        try:
            await agent.ainvoke({"messages": [{"role": "user", "content": "execute"}]}, cfg)
        except RuntimeError as exc:
            failed = str(exc) == "synthetic transient"
        assert failed and executions == ["original"], (failed, executions)
        result = await agent.ainvoke(None, cfg)
        assert result["messages"][-1].content == "done:original"
        assert executions == ["original"]

    async def stream():
        agent = create_agent(model=Streaming(case={"kind": "text"}), tools=[])
        chunks, final = [], None
        async for mode, event in agent.astream(
            {"messages": [{"role": "user", "content": "summarize"}]},
            stream_mode=["messages", "values"],
        ):
            if mode == "messages" and isinstance(event[0].content, str) and event[0].content:
                chunks.append(event[0].content)
            if mode == "values":
                final = event["messages"][-1].content
        assert chunks == ["收敛", "完成"] and final == "收敛完成", (chunks, final)

    rows = []
    for name, fn in (("failed_model_retry_preserves_completed_tool", retry),
                     ("stream_toolless_text", stream)):
        try:
            await fn()
            rows.append({"id": name, "status": "passed"})
        except Exception as exc:
            rows.append({"id": name, "status": "failed", "error_type": type(exc).__name__})
    return {"cases": rows}


def native_streaming():
    # These are the actual v3 loop/provider tests, all standalone and mock-only.
    sys.path.insert(0, str(BACKEND))
    namespace = runpy.run_path(str(BACKEND / "tests/test_agent_streaming.py"))
    rows = []
    for name, fn in namespace.items():
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                rows.append({"id": name, "status": "passed"})
            except Exception as exc:
                rows.append({"id": name, "status": "failed", "error_type": type(exc).__name__})
    return {"cases": rows}


def child_main(kind):
    block_network()
    sys.path.insert(0, str(ROOT))
    if kind == "upstream_extra":
        print(json.dumps(asyncio.run(upstream_extra()), ensure_ascii=False))
    elif kind == "native_streaming":
        print(json.dumps(native_streaming(), ensure_ascii=False))
    else:
        runpy.run_path(str(ROOT / f"{kind}.py"), run_name="__main__")


def child(python, kind):
    system_keys = {"PATH", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TEMP", "TMP",
                   "USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA", "LANG", "LC_ALL"}
    env = {key: val for key, val in os.environ.items() if key.upper() in system_keys}
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8",
               LANGSMITH_TRACING="false", LANGCHAIN_TRACING="false",
               LANGCHAIN_TRACING_V2="false", LANGSMITH_API_KEY="")
    try:
        proc = subprocess.run(
            [str(python), "-B", str(Path(__file__).resolve()), "--child", kind],
            cwd=BACKEND, env=env, capture_output=True, encoding="utf-8", timeout=120,
        )
        if proc.returncode:
            return {"status": "error", "exit_code": proc.returncode}
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError) as exc:
        return {"status": "error", "error_type": type(exc).__name__}


def compare_cases(upstream, native):
    def observed(data):
        return {row["id"]: row for row in data.get("cases", [])}

    left, right = observed(upstream), observed(native)
    rows = []
    for case in cases():
        name = case["id"]
        a, b = left.get(name, {"status": "not_run"}), right.get(name, {"status": "not_run"})
        if a.get("status") != "observed" or a.get("observation") != case["expected"]:
            status = "baseline_error"
        elif b.get("status") == "unsupported":
            status = "unsupported"
        elif b.get("status") != "observed":
            status = "error"
        else:
            status = "aligned" if b.get("observation") == a.get("observation") else "different"
        rows.append({"id": name, "status": status, "expected": case["expected"],
                     "upstream": a, "native": b})
    return rows


def source_hashes():
    paths = [ROOT / name for name in ("cases.json", "common.py", "uv.lock",
             "upstream.py", "native.py", "native_safety.py", Path(__file__).name)]
    paths.append(BACKEND / "tests/test_agent_streaming.py")
    paths.extend(sorted((BACKEND / "app/core/agent").rglob("*.py")))
    return {p.relative_to(BACKEND).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in paths}


def build_report(upstream_python, native_python):
    upstream = child(upstream_python, "upstream")
    native = child(native_python, "native")
    safety = child(native_python, "native_safety")
    upstream_more = child(upstream_python, "upstream_extra")
    native_more = child(native_python, "native_streaming")
    rows = compare_cases(upstream, native)
    locked = {row["name"]: row["version"] for row in tomllib.loads(
        (ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]}
    installed = upstream.get("installed_packages", {})
    drift = [{"package": key, "installed": ver, "locked": locked.get(key)}
             for key, ver in sorted(installed.items()) if locked.get(key) != ver]
    absent = sorted(set(locked) - set(installed))
    upstream_extra_status = {r["id"]: r["status"] for r in upstream_more.get("cases", [])}
    native_safety_status = {r["id"]: r["status"] for r in safety.get("cases", [])}
    native_stream_status = {r["id"]: r["status"] for r in native_more.get("cases", [])}
    # "No mismatch" checks installed versions, not wheel hashes, selected
    # platform extras, or that uv sync --frozen ran. No full parity claim.
    report = {
        "scope": "offline synthetic behavior; in-memory only; no model quality or enterprise SLA",
        "cases": rows,
        "upstream_packages": upstream.get("packages", {}),
        "installed_versions_match_lock": bool(installed) and not drift,
        "installed_vs_lock_drift": drift,
        "lock_packages_absent": absent,
        "native_safety": safety,
        "upstream_extra": upstream_more,
        "native_streaming": native_more,
        "cross_engine_extra": [
            {"case": "retry_after_completed_tool", "upstream": upstream_extra_status.get(
                "failed_model_retry_preserves_completed_tool", "not_run"),
             "native": native_safety_status.get("failed_model_retry_preserves_completed_tool", "not_run")},
            {"case": "ordered_text_deltas", "upstream": upstream_extra_status.get("stream_toolless_text", "not_run"),
             "native": native_stream_status.get("test_loop_uses_streaming_on_toolless_round_with_sink", "not_run")},
        ],
        "agentscope": {"status": "not_run", "reason": "No version-pinned adapter in current suite"},
        "source_sha256": source_hashes(),
    }
    report["summary"] = {s: sum(r["status"] == s for r in rows) for s in
                         ("aligned", "unsupported", "different", "error", "baseline_error")}
    report["parity_gate_passed"] = False
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream-python", type=Path)
    parser.add_argument("--native-python", type=Path)
    parser.add_argument("--child", choices=("upstream", "native", "native_safety",
                                           "upstream_extra", "native_streaming"))
    args = parser.parse_args()
    if args.child:
        child_main(args.child)
        return 0
    if not args.upstream_python or not args.native_python:
        parser.error("Both isolated Python interpreters are required")
    report = build_report(args.upstream_python.resolve(), args.native_python.resolve())
    print(json.dumps(report, ensure_ascii=False, indent=2))
    # This slice is diagnostic only. Missing AgentScope, unsupported behaviors,
    # drift or untested operational semantics cannot pass the parity gate.
    return 1


if __name__ == "__main__":
    sys.exit(main())
