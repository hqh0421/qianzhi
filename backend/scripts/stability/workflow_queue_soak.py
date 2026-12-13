"""Opt-in isolated PG16 recovery soak for V30-WP-03-6; uses no application database."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
TEST_FILE = "evals/upstream_alignment/test_workflow_queue_pg.py"
FAULT_TEST = "test_worker_hard_exit_before_execution_then_recovery"
HEALTHY_TEST = "test_worker_healthy_probe_for_soak"
MARKER = "@@QUEUE_SOAK@@"
ISOLATED_KEYS = ("DATABASE_URL", "QIANZHI_ALIGNMENT_POSTGRES_DSN")


class SoakError(Exception):
    """Only safe operation names may appear in the report."""


def run(argv, label, *, env=None, timeout=30):
    try:
        result = subprocess.run(
            argv, cwd=BACKEND, env=env, timeout=timeout,
            text=True, encoding="utf-8", errors="replace", capture_output=True, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SoakError(f"{label}: {type(exc).__name__}") from None
    if result.returncode != 0:
        raise SoakError(f"{label}: exit {result.returncode}")
    return result.stdout.strip()


def _read_probe(output, fault):
    # pytest may put a progress character before the marker.
    found = [line.split(MARKER, 1)[1] for line in output.splitlines() if MARKER in line]
    if len(found) != 1:
        raise SoakError("probe did not produce one verified report (possibly skipped)")
    item = json.loads(found[0])
    if (
        item["fault"] != ("after-claim-before-execution" if fault else None)
        or item["inertEndExecutions"] != 1
        or item["terminalStatus"] != "succeeded"
        or item["leasedRows"] != 0
    ):
        raise SoakError("probe reported an unexpected outcome")
    return item


def probe(env, fault):
    test = FAULT_TEST if fault else HEALTHY_TEST
    result = run(
        [sys.executable, "-B", "-m", "pytest", "-q", "-s", "-p", "no:cacheprovider", f"{TEST_FILE}::{test}"],
        test, env=env, timeout=150,
    )
    return _read_probe(result, fault)


def _wait_pg(dsn, db):
    import psycopg

    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            with psycopg.connect(dsn, connect_timeout=2) as conn:
                version, current = conn.execute(
                    "SELECT current_setting('server_version_num')::int, current_database()"
                ).fetchone()
            if version // 10000 != 16 or current != db:
                raise SoakError("expected disposable PostgreSQL 16 database")
            return
        except psycopg.OperationalError:
            time.sleep(1)
    raise SoakError("disposable PostgreSQL startup timed out")


def exercise(args, report):
    if any(name in os.environ for name in (*ISOLATED_KEYS, "DOCKER_HOST", "DOCKER_CONTEXT")):
        raise SoakError("remove inherited database/Docker endpoint overrides; this command creates its own")
    endpoint = run(
        ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"], "inspect Docker endpoint"
    )
    if not (endpoint.startswith("unix:///") or endpoint.startswith("npipe:////./pipe/")):
        raise SoakError("a local Docker endpoint is required")
    nonce = uuid.uuid4().hex
    db = f"qz_queue_soak_{nonce}"
    password = uuid.uuid4().hex
    docker_env = {**os.environ, "POSTGRES_PASSWORD": password}
    report["gitRevision"] = run(["git", "rev-parse", "HEAD"], "read Git revision")
    report["backendWorktreeDirty"] = bool(run([
        "git", "status", "--porcelain", "--untracked-files=all", "--", ".",
    ], "check backend worktree"))
    container_id = run([
        "docker", "create", "--pull", "never", "--name", db, "--label", "qianzhi.queue-soak=" + nonce,
        "--publish", "127.0.0.1::5432", "--env", "POSTGRES_PASSWORD", "--env", f"POSTGRES_DB={db}",
        "postgres:16-alpine",
    ], "create disposable PostgreSQL", env=docker_env)
    try:
        run(["docker", "start", container_id], "start disposable PostgreSQL")
        mapping = run(["docker", "port", container_id, "5432/tcp"], "read loopback port mapping")
        host, separator, port = mapping.rpartition(":")
        if not separator or host != "127.0.0.1" or not port.isdecimal() or not 0 < int(port) <= 65535:
            raise SoakError("expected one Docker port bound exclusively to IPv4 loopback")
        dsn = f"postgresql://postgres:{password}@127.0.0.1:{port}/{db}"
        _wait_pg(dsn, db)
        env = dict(
            os.environ,
            DATABASE_URL=dsn.replace("postgresql://", "postgresql+asyncpg://", 1),
            QIANZHI_ALIGNMENT_POSTGRES_DSN=dsn,
            QIANZHI_QUEUE_SOAK_REPORT="1",
            PYTHONIOENCODING="utf-8",
        )
        for key in ("PYTEST_ADDOPTS", "PYTHONOPTIMIZE"):
            env.pop(key, None)
        start = time.monotonic()
        if args.smoke:
            for fault in (True, False):
                report["probes"].append(probe(env, fault))
        else:
            next_fault = 0
            next_normal = args.probe_every_seconds
            while True:
                due = min(next_fault, next_normal)
                if due >= args.duration_seconds:
                    time.sleep(max(0, start + args.duration_seconds - time.monotonic()))
                    break
                time.sleep(max(0, start + due - time.monotonic()))
                fault = next_fault <= next_normal
                elapsed = time.monotonic() - start
                # Do not catch up missed fault intervals by injecting a burst of faults.
                if elapsed > args.duration_seconds or (fault and elapsed - due >= args.fault_every_seconds):
                    raise SoakError("requested soak cadence was missed")
                item = probe(env, fault)
                item["startedAtSecond"] = round(elapsed, 3)
                report["probes"].append(item)
                if fault:
                    next_fault += args.fault_every_seconds
                if not fault or due == next_normal:
                    next_normal += args.probe_every_seconds
        report["elapsedSeconds"] = round(time.monotonic() - start, 3)
    finally:
        run(["docker", "rm", "--force", "--volumes", container_id], "remove owned disposable PostgreSQL")
        report["containerRemoved"] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--smoke", action="store_true", help="one fault drill plus a healthy probe")
    mode.add_argument("--duration-seconds", type=int, help="schedule probes over this period (28800 = 8h)")
    parser.add_argument("--fault-every-seconds", type=int, default=3600)
    parser.add_argument("--probe-every-seconds", type=int, default=120)
    args = parser.parse_args()
    if (
        not 30 <= args.probe_every_seconds <= args.fault_every_seconds <= 86400
        or (not args.smoke and not 30 <= args.duration_seconds <= 86400)
    ):
        parser.error("expected each interval and duration to be 30–86400 seconds; probe interval <= fault interval")
    report = {
        "mode": "smoke" if args.smoke else "scheduled-probes",
        "requestedSeconds": args.duration_seconds,
        "faultIntervalSeconds": args.fault_every_seconds,
        "probeIntervalSeconds": args.probe_every_seconds,
        "containerRemoved": False,
        "probes": [],
    }
    try:
        exercise(args, report)
    except (Exception, KeyboardInterrupt) as exc:
        report["status"] = "failed"
        report["error"] = str(exc) if isinstance(exc, SoakError) else type(exc).__name__
    else:
        report["status"] = "passed"
    report["faultsVerified"] = sum(item["fault"] is not None for item in report["probes"])
    print(json.dumps(report, sort_keys=True))
    return int(report["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
