"""Fixed-load PostgreSQL benchmark for Native Agent capacity admission."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import platform
import statistics
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from psycopg import AsyncConnection, sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.rows import dict_row

from app.core.agent.postgres_persistence import AgentCapacityExceededError, PostgresAgentPersistence


@dataclass(frozen=True)
class CapacityBenchmarkConfig:
    capacity_slots: int = 2
    concurrent_runs: int = 8
    rounds: int = 5
    lease_hold_ms: int = 300
    capacity_wait_ms: int = 200
    connection_sample_ms: int = 10

    def validate(self) -> None:
        bounds = (
            ("capacity_slots", self.capacity_slots, 1, 64),
            ("concurrent_runs", self.concurrent_runs, 1, 256),
            ("rounds", self.rounds, 1, 100),
            ("lease_hold_ms", self.lease_hold_ms, 1, 60_000),
            ("capacity_wait_ms", self.capacity_wait_ms, 0, 30_000),
            ("connection_sample_ms", self.connection_sample_ms, 1, 1_000),
        )
        for name, value, minimum, maximum in bounds:
            if not minimum <= value <= maximum:
                raise ValueError(f"{name} must be between {minimum} and {maximum}")


def percentile(values: list[float], ratio: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, round((len(ordered) - 1) * ratio))
    return round(ordered[index], 3)


def _latency_summary(values: list[float]) -> dict[str, float | None]:
    return {
        "mean": round(statistics.fmean(values), 3) if values else None,
        "p50": percentile(values, 0.50),
        "p95": percentile(values, 0.95),
        "max": round(max(values), 3) if values else None,
    }


def summarize_results(
    outcomes: list[dict[str, Any]],
    *,
    elapsed_seconds: float,
    baseline_connections: int,
    connection_samples: list[int],
    peak_active_leases: int,
) -> dict[str, Any]:
    admitted = [item for item in outcomes if item["status"] == "admitted"]
    rejected = [item for item in outcomes if item["status"] == "rejected"]
    errors = [item for item in outcomes if item["status"] == "error"]
    offered = len(outcomes)
    peak_connections = max(connection_samples, default=baseline_connections)
    return {
        "offered_runs": offered,
        "admitted_runs": len(admitted),
        "completed_runs": sum(bool(item.get("completed")) for item in admitted),
        "rejected_runs": len(rejected),
        "error_runs": len(errors),
        "rejection_rate": round(len(rejected) / offered, 4) if offered else 0,
        "elapsed_ms": round(elapsed_seconds * 1000, 3),
        "completion_throughput_per_second": round(len(admitted) / elapsed_seconds, 3)
        if elapsed_seconds > 0
        else None,
        "admission_wait_ms": _latency_summary([float(item["wait_ms"]) for item in admitted]),
        "rejection_wait_ms": _latency_summary([float(item["wait_ms"]) for item in rejected]),
        "peak_active_leases": peak_active_leases,
        "connections": {
            "baseline": baseline_connections,
            "peak": peak_connections,
            "peak_delta": max(0, peak_connections - baseline_connections),
            "samples": len(connection_samples),
        },
        "errors": [{"type": item.get("type", "unknown")} for item in errors],
    }


def evaluate_benchmark_gate(report: dict[str, Any]) -> dict[str, Any]:
    profile = report["profile"]
    metrics = report["metrics"]
    offered = profile["rounds"] * profile["concurrent_runs"]
    minimum_admissions = min(profile["capacity_slots"], profile["concurrent_runs"]) * profile["rounds"]
    checks = [
        {
            "name": "all_attempts_accounted_for",
            "passed": metrics["offered_runs"] == offered,
            "observed": metrics["offered_runs"],
            "expected": offered,
        },
        {
            "name": "capacity_limit_respected",
            "passed": metrics["peak_active_leases"] <= profile["capacity_slots"],
            "observed": metrics["peak_active_leases"],
            "expected_max": profile["capacity_slots"],
        },
        {
            "name": "admitted_runs_complete",
            "passed": metrics["completed_runs"] == metrics["admitted_runs"],
            "observed": metrics["completed_runs"],
            "expected": metrics["admitted_runs"],
        },
        {
            "name": "capacity_makes_progress",
            "passed": metrics["admitted_runs"] >= minimum_admissions,
            "observed": metrics["admitted_runs"],
            "expected_min": minimum_admissions,
        },
        {
            "name": "connection_sampling_recorded",
            "passed": metrics["connections"]["samples"] > 0
            and metrics["connections"]["peak"] >= metrics["connections"]["baseline"],
            "observed": metrics["connections"]["samples"],
            "expected_min": 1,
        },
        {
            "name": "no_unexpected_errors",
            "passed": metrics["error_runs"] == 0,
            "observed": metrics["error_runs"],
            "expected": 0,
        },
    ]
    overloaded = profile["concurrent_runs"] > profile["capacity_slots"]
    holders_outlast_wait = profile["lease_hold_ms"] > profile["capacity_wait_ms"]
    if overloaded and holders_outlast_wait:
        checks.append(
            {
                "name": "overload_is_rejected",
                "passed": metrics["rejected_runs"] > 0,
                "observed": metrics["rejected_runs"],
                "expected_min": 1,
            }
        )
    return {"passed": all(item["passed"] for item in checks), "checks": checks}


def _tagged_dsn(dsn: str, application_name: str) -> str:
    return make_conninfo(**dict(conninfo_to_dict(dsn), application_name=application_name, connect_timeout="5"))


async def run_benchmark(dsn: str, config: CapacityBenchmarkConfig) -> dict[str, Any]:
    config.validate()
    token = uuid4().hex[:16]
    schema = f"qz_capacity_bench_{token}"
    application_name = f"qianzhi_capacity_{token}"
    persistence_dsn = _tagged_dsn(dsn, application_name)
    monitor_dsn = _tagged_dsn(dsn, f"qianzhi_capacity_monitor_{token}")
    outcomes: list[dict[str, Any]] = []
    connection_samples: list[int] = []
    active_leases = 0
    peak_active_leases = 0
    monitor_stop = asyncio.Event()
    schema_removed = False

    monitor = await AsyncConnection.connect(monitor_dsn, autocommit=True, row_factory=dict_row)
    try:
        async with PostgresAgentPersistence(
            persistence_dsn,
            schema=schema,
            max_concurrent_runs=config.capacity_slots,
            capacity_wait_seconds=config.capacity_wait_ms / 1000,
        ).open(setup=True) as persistence:
            baseline_row = await (
                await monitor.execute(
                    "SELECT count(*) AS connections FROM pg_stat_activity WHERE application_name = %s",
                    (application_name,),
                )
            ).fetchone()
            baseline_connections = int(baseline_row["connections"])

            async def sample_connections() -> None:
                while not monitor_stop.is_set():
                    row = await (
                        await monitor.execute(
                            "SELECT count(*) AS connections FROM pg_stat_activity WHERE application_name = %s",
                            (application_name,),
                        )
                    ).fetchone()
                    connection_samples.append(int(row["connections"]))
                    try:
                        await asyncio.wait_for(
                            monitor_stop.wait(), timeout=config.connection_sample_ms / 1000
                        )
                    except TimeoutError:
                        pass

            async def attempt(round_index: int, run_index: int, start: asyncio.Event) -> dict[str, Any]:
                nonlocal active_leases, peak_active_leases
                await start.wait()
                started = time.perf_counter()
                thread_id = f"capacity-benchmark:{token}:{round_index}:{run_index}"
                try:
                    async with persistence.admitted_lease(
                        thread_id,
                        tenant_id=f"capacity-tenant-{run_index % 2}",
                    ):
                        wait_ms = (time.perf_counter() - started) * 1000
                        active_leases += 1
                        peak_active_leases = max(peak_active_leases, active_leases)
                        try:
                            await asyncio.sleep(config.lease_hold_ms / 1000)
                        finally:
                            active_leases -= 1
                        return {"status": "admitted", "wait_ms": round(wait_ms, 3), "completed": True}
                except AgentCapacityExceededError as exc:
                    return {"status": "rejected", "wait_ms": round(exc.waited_seconds * 1000, 3)}
                except Exception as exc:
                    return {"status": "error", "wait_ms": round((time.perf_counter() - started) * 1000, 3),
                            "type": type(exc).__name__}

            sampler = asyncio.create_task(sample_connections())
            benchmark_started = time.perf_counter()
            try:
                for round_index in range(config.rounds):
                    start = asyncio.Event()
                    tasks = [
                        asyncio.create_task(attempt(round_index, run_index, start))
                        for run_index in range(config.concurrent_runs)
                    ]
                    start.set()
                    outcomes.extend(await asyncio.gather(*tasks))
            finally:
                monitor_stop.set()
                await sampler
            elapsed_seconds = time.perf_counter() - benchmark_started
            metrics = summarize_results(
                outcomes,
                elapsed_seconds=elapsed_seconds,
                baseline_connections=baseline_connections,
                connection_samples=connection_samples,
                peak_active_leases=peak_active_leases,
            )
            server = await (await monitor.execute("SHOW server_version")).fetchone()
            backend_root = Path(__file__).resolve().parents[1]
            source_paths = (
                "evals/benchmark_agent_capacity.py",
                "app/core/agent/postgres_persistence.py",
                "app/core/agent/postgres_admission_queue.py",
            )
            report = {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "profile": {
                    "capacity_slots": config.capacity_slots,
                    "concurrent_runs": config.concurrent_runs,
                    "rounds": config.rounds,
                    "lease_hold_ms": config.lease_hold_ms,
                    "capacity_wait_ms": config.capacity_wait_ms,
                    "connection_sample_ms": config.connection_sample_ms,
                },
                "environment": {
                    "database": conninfo_to_dict(dsn).get("dbname"),
                    "postgresql": server["server_version"],
                    "os": platform.system(),
                    "os_release": platform.release(),
                    "logical_cpus": os.cpu_count(),
                    "python": platform.python_version(),
                },
                "source_sha256": {
                    path: hashlib.sha256((backend_root / path).read_bytes()).hexdigest() for path in source_paths
                },
                "metrics": metrics,
            }
            report["quality_gate"] = evaluate_benchmark_gate(report)
    finally:
        await monitor.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
        schema_removed = True
        await monitor.close()
    report["schema_removed"] = schema_removed
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark Native Agent PostgreSQL capacity admission")
    parser.add_argument("--dsn", default=os.environ.get("QIANZHI_ALIGNMENT_POSTGRES_DSN"))
    parser.add_argument("--capacity-slots", type=int, default=2)
    parser.add_argument("--concurrent-runs", type=int, default=8)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--lease-hold-ms", type=int, default=300)
    parser.add_argument("--capacity-wait-ms", type=int, default=200)
    parser.add_argument("--connection-sample-ms", type=int, default=10)
    parser.add_argument("--output-path", type=Path)
    args = parser.parse_args()
    if not args.dsn:
        parser.error("--dsn or QIANZHI_ALIGNMENT_POSTGRES_DSN is required")
    config = CapacityBenchmarkConfig(
        capacity_slots=args.capacity_slots,
        concurrent_runs=args.concurrent_runs,
        rounds=args.rounds,
        lease_hold_ms=args.lease_hold_ms,
        capacity_wait_ms=args.capacity_wait_ms,
        connection_sample_ms=args.connection_sample_ms,
    )
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if os.name == "nt" else None) as runner:
        report = runner.run(run_benchmark(args.dsn, config))
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output_path:
        args.output_path.parent.mkdir(parents=True, exist_ok=True)
        args.output_path.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if report["quality_gate"]["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
