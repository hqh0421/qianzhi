"""Explicit opt-in integration gate. Known gaps remain failures in the strict CLI."""

import json

from compare import KNOWN_GAPS, ROOT, build_report, compare_case


def test_locked_upstream_against_qianzhi():
    report = build_report()
    (ROOT / "latest-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    failures = [row for row in report["cases"] if row["status"] != "aligned"]
    assert {row["id"] for row in failures} == KNOWN_GAPS, failures
    assert all(row["status"] == "unsupported" for row in failures), failures


def test_difference_and_broken_baseline_are_never_counted_as_aligned():
    case = {"id": "probe", "capability": "F02", "expected": {"answer": "right"}}
    expected = {"status": "observed", "observation": {"answer": "right"}}
    wrong = {"status": "observed", "observation": {"answer": "wrong"}}
    assert compare_case(case, expected, wrong)["status"] == "different"
    assert compare_case(case, wrong, wrong)["status"] == "baseline_error"
    assert compare_case(case, expected, {"status": "error"})["status"] == "error"
    assert compare_case(case, expected, {"status": "unsupported"})["status"] == "unsupported"
