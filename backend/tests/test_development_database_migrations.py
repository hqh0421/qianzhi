from pathlib import Path

from app.db import migrations


def test_development_startup_upgrades_database_to_head(monkeypatch) -> None:
    calls = []

    def fake_upgrade(config, revision: str) -> None:
        calls.append((config, revision))

    monkeypatch.setattr(migrations.command, "upgrade", fake_upgrade)
    monkeypatch.setenv("QIANZHI_AUTO_MIGRATE_ON_START", "true")

    assert migrations.upgrade_database_for_development("development") is True
    assert len(calls) == 1

    config, revision = calls[0]
    assert revision == "head"
    assert Path(config.config_file_name).resolve() == migrations._BACKEND_DIR / "alembic.ini"
    assert Path(config.get_main_option("script_location")).resolve() == migrations._BACKEND_DIR / "migrations"


def test_development_startup_does_not_auto_migrate_by_default(monkeypatch) -> None:
    def fail_upgrade(*_args, **_kwargs) -> None:
        raise AssertionError("Alembic upgrade must be opt-in during API startup")

    monkeypatch.delenv("QIANZHI_AUTO_MIGRATE_ON_START", raising=False)
    monkeypatch.setattr(migrations.command, "upgrade", fail_upgrade)

    assert migrations.upgrade_database_for_development("development") is False


def test_non_development_startup_does_not_modify_database(monkeypatch) -> None:
    def fail_upgrade(*_args, **_kwargs) -> None:
        raise AssertionError("Alembic upgrade must not run outside development")

    monkeypatch.setattr(migrations.command, "upgrade", fail_upgrade)

    assert migrations.upgrade_database_for_development("production") is False
