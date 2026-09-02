"""Deterministic failure classification and result verification for browser tasks."""

from __future__ import annotations

import hashlib
import re
from typing import Any, Literal

RpaFailureCode = Literal[
    "element_not_found",
    "stale_ref",
    "page_not_ready",
    "unexpected_popup",
    "navigation_changed",
    "verification_failed",
    "session_lost",
    "site_blocked",
    "worker_timeout",
    "worker_failed",
]

_FAILURE_PATTERNS: tuple[tuple[RpaFailureCode, re.Pattern[str]], ...] = (
    ("stale_ref", re.compile(r"stale|invalid.+ref|ref.+expired", re.IGNORECASE)),
    ("element_not_found", re.compile(r"element.+not found|locator.+not found|no element|not visible", re.IGNORECASE)),
    ("page_not_ready", re.compile(r"timeout.+waiting|page.+loading|networkidle|not ready", re.IGNORECASE)),
    ("unexpected_popup", re.compile(r"unexpected.+(?:popup|dialog)|intercepted|overlay", re.IGNORECASE)),
    ("navigation_changed", re.compile(r"navigation_domain_not_allowed|unexpected.+(?:url|navigation)", re.IGNORECASE)),
    (
        "session_lost",
        re.compile(r"session.+(?:closed|lost|expired)|target.+closed|browser.+disconnected", re.IGNORECASE),
    ),
    ("site_blocked", re.compile(r"captcha|access denied|forbidden|cloudflare|site blocked", re.IGNORECASE)),
    ("worker_timeout", re.compile(r"command_timeout|timed.?out", re.IGNORECASE)),
)


def classify_rpa_failure(value: object) -> RpaFailureCode:
    """Map unstable runner strings to a stable product failure taxonomy."""
    text = str(value or "")
    for code, pattern in _FAILURE_PATTERNS:
        if pattern.search(text):
            return code
    return "worker_failed"


def verify_browser_task(
    worker_steps: list[dict[str, Any]],
    criteria: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Verify task evidence independently from the planning agent's completion claim."""
    checks: list[dict[str, Any]] = []
    criteria = criteria or {}
    if not worker_steps:
        return {
            "passed": False,
            "reasonCode": "verification_failed",
            "checks": [{"name": "worker_steps_present", "passed": False}],
        }

    steps_ok = all(bool(step.get("ok", True)) for step in worker_steps)
    checks.append({"name": "worker_steps_succeeded", "passed": steps_ok})
    evidence = "\n".join(str(step.get("stdout") or "") for step in worker_steps)
    normalized = evidence.casefold()

    minimum_text_length = int(criteria.get("minimum_text_length") or 0)
    if minimum_text_length:
        checks.append(
            {
                "name": "minimum_text_length",
                "passed": len(evidence.strip()) >= minimum_text_length,
                "expected": minimum_text_length,
                "actual": len(evidence.strip()),
            }
        )

    for expected in criteria.get("text_contains") or []:
        checks.append(
            {
                "name": "text_contains",
                "passed": str(expected).casefold() in normalized,
                "expected": str(expected),
            }
        )
    for forbidden in criteria.get("text_not_contains") or []:
        checks.append(
            {
                "name": "text_not_contains",
                "passed": str(forbidden).casefold() not in normalized,
                "expected": str(forbidden),
            }
        )

    passed = all(bool(check["passed"]) for check in checks)
    return {
        "passed": passed,
        "reasonCode": "verified" if passed else "verification_failed",
        "checks": checks,
        "evidenceLength": len(evidence),
    }


def build_rpa_write_audit(
    requested_steps: list[dict[str, Any]],
    worker_steps: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build a value-free audit record for browser writes."""
    worker_by_semantic: dict[str, list[dict[str, Any]]] = {}
    for step in worker_steps:
        semantic = str(step.get("semanticAction") or step.get("action") or "")
        worker_by_semantic.setdefault(semantic, []).append(step)

    def digest(value: object) -> str | None:
        text = str(value or "")
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16] if text else None

    actions = []
    for requested in requested_steps:
        action = str(requested.get("action") or "")
        if action not in {"fill_field", "upload", "save_draft", "submit"}:
            continue
        semantic = "fill" if action == "fill_field" else action
        evidence = (worker_by_semantic.get(action) or worker_by_semantic.get(semantic) or [{}])[0]
        actions.append(
            {
                "action": action,
                "targetHash": digest(requested.get("selector")),
                "idempotencyKeyHash": digest(requested.get("idempotency_key") or requested.get("idempotencyKey")),
                "postconditionHash": digest(requested.get("expected_text") or requested.get("expectedText")),
                "succeeded": bool(evidence.get("ok")),
                "deduplicated": bool(evidence.get("deduplicated")),
                "postconditionPassed": bool((evidence.get("postcondition") or {}).get("passed")),
            }
        )
    return {"actions": actions, "containsSensitiveValues": False}
