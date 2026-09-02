from pathlib import Path

from app.core.agent.tools.web_retrieval import CancelBrowserTaskInput, GetBrowserTaskInput
from app.services.rpa_browser_task_service import _digest


def test_task_identifiers_accept_task_id_without_raw_session() -> None:
    assert GetBrowserTaskInput(taskId="task-1").task_id == "task-1"
    parsed = CancelBrowserTaskInput(taskId="task-1")
    assert parsed.task_id == "task-1"
    assert parsed.browser_session_id is None


def test_cancel_requires_session_or_task_identifier() -> None:
    try:
        CancelBrowserTaskInput()
    except ValueError as exc:
        assert "至少提供一个" in str(exc)
    else:
        raise AssertionError("empty cancel input must be rejected")


def test_session_identifier_is_only_persisted_as_hash() -> None:
    raw = "ws://steel.internal/session/secret?apiKey=credential"
    digest = _digest(raw)
    assert raw not in digest
    assert len(digest) == 64


def test_rpa_task_migration_has_task_step_checkpoint_tables() -> None:
    migration = (
        Path(__file__).resolve().parents[1] / "migrations/versions/20260901_0056_add_rpa_browser_tasks.py"
    ).read_text(encoding="utf-8")
    for table in ("rpa_browser_tasks", "rpa_browser_steps", "rpa_browser_checkpoints"):
        assert f'"{table}"' in migration
    assert 'down_revision = "20260831_0055"' in migration
    assert "browser_session_hash" in migration
    assert "cdp_url" not in migration.lower()


def test_rpa_task_schema_is_in_fresh_install_baselines() -> None:
    root = Path(__file__).resolve().parents[2]
    baselines = (
        root / "backend/sql/legacy_init.sql",
        root / "docker/volumes/db/legacy_init.sql",
        root / "dist/qianzhi-stack-latest/volumes/db/init.sql",
    )
    for path in baselines:
        sql = path.read_text(encoding="utf-8")
        assert "CREATE TABLE IF NOT EXISTS rpa_browser_tasks" in sql
        assert "CREATE TABLE IF NOT EXISTS rpa_browser_steps" in sql
        assert "CREATE TABLE IF NOT EXISTS rpa_browser_checkpoints" in sql
