import pytest

from evals.benchmark_agent_capacity import (
    CapacityBenchmarkConfig,
    evaluate_benchmark_gate,
    percentile,
    summarize_results,
)


def test_capacity_benchmark_config_is_hard_bounded():
    CapacityBenchmarkConfig().validate()
    with pytest.raises(ValueError, match="capacity_slots"):
        CapacityBenchmarkConfig(capacity_slots=0).validate()
    with pytest.raises(ValueError, match="concurrent_runs"):
        CapacityBenchmarkConfig(concurrent_runs=257).validate()
    with pytest.raises(ValueError, match="capacity_wait_ms"):
        CapacityBenchmarkConfig(capacity_wait_ms=30_001).validate()


def test_capacity_benchmark_summary_records_required_metrics():
    report = summarize_results(
        [
            {"status": "admitted", "wait_ms": 1.0, "completed": True},
            {"status": "admitted", "wait_ms": 3.0, "completed": True},
            {"status": "rejected", "wait_ms": 100.0},
            {"status": "rejected", "wait_ms": 101.0},
        ],
        elapsed_seconds=0.5,
        baseline_connections=1,
        connection_samples=[1, 5, 3],
        peak_active_leases=2,
    )

    assert report["offered_runs"] == 4
    assert report["admitted_runs"] == 2
    assert report["rejection_rate"] == 0.5
    assert report["completion_throughput_per_second"] == 4.0
    assert report["admission_wait_ms"] == {"mean": 2.0, "p50": 1.0, "p95": 3.0, "max": 3.0}
    assert report["connections"] == {"baseline": 1, "peak": 5, "peak_delta": 4, "samples": 3}


def test_capacity_benchmark_gate_checks_invariants_not_machine_specific_latency():
    report = {
        "profile": {
            "capacity_slots": 2,
            "concurrent_runs": 4,
            "rounds": 1,
            "lease_hold_ms": 250,
            "capacity_wait_ms": 100,
        },
        "metrics": {
            "offered_runs": 4,
            "admitted_runs": 2,
            "completed_runs": 2,
            "rejected_runs": 2,
            "error_runs": 0,
            "peak_active_leases": 2,
            "connections": {"baseline": 1, "peak": 5, "samples": 3},
        },
    }

    assert evaluate_benchmark_gate(report)["passed"] is True
    report["metrics"]["peak_active_leases"] = 3
    failed = evaluate_benchmark_gate(report)
    assert failed["passed"] is False
    assert next(item for item in failed["checks"] if item["name"] == "capacity_limit_respected")["passed"] is False


def test_capacity_benchmark_percentile_is_deterministic():
    assert percentile([4.0, 1.0, 3.0, 2.0], 0.50) == 3.0
    assert percentile([], 0.95) is None
