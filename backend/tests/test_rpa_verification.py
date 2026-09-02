from app.core.agent.rpa_verification import build_rpa_write_audit, classify_rpa_failure, verify_browser_task


def test_classify_rpa_failure_uses_stable_codes() -> None:
    assert classify_rpa_failure("locator element not found") == "element_not_found"
    assert classify_rpa_failure("ref expired after navigation") == "stale_ref"
    assert classify_rpa_failure("command_timeout") == "worker_timeout"
    assert classify_rpa_failure("browser disconnected and session closed") == "session_lost"


def test_verify_browser_task_checks_evidence_not_agent_claim() -> None:
    result = verify_browser_task(
        [{"ok": True, "stdout": "草稿已保存 10:32"}],
        {"text_contains": ["草稿已保存"], "text_not_contains": ["保存失败"], "minimum_text_length": 5},
    )
    assert result["passed"] is True
    assert result["reasonCode"] == "verified"


def test_verify_browser_task_rejects_missing_postcondition() -> None:
    result = verify_browser_task(
        [{"ok": True, "stdout": "编辑器"}],
        {"text_contains": ["草稿已保存"]},
    )
    assert result["passed"] is False
    assert result["reasonCode"] == "verification_failed"


def test_verify_browser_task_rejects_failed_worker_step() -> None:
    result = verify_browser_task([{"ok": False, "stderr": "element not found"}])
    assert result["passed"] is False


def test_write_audit_never_contains_values_paths_or_page_evidence() -> None:
    audit = build_rpa_write_audit(
        [
            {
                "action": "fill_field",
                "selector": "#content",
                "value": "secret article body",
            },
            {
                "action": "upload",
                "selector": "input[type=file]",
                "fileRef": "/tmp/qianzhi-rpa/uploads/private.png",
                "idempotencyKey": "upload-private-1",
            },
        ],
        [
            {
                "action": "fill",
                "semanticAction": "fill_field",
                "ok": True,
                "postcondition": {"passed": True, "evidence": "private page text"},
            },
            {"action": "upload", "ok": True, "postcondition": {"passed": True}},
        ],
    )
    serialized = str(audit)
    assert audit["containsSensitiveValues"] is False
    assert "secret article body" not in serialized
    assert "private.png" not in serialized
    assert "private page text" not in serialized
