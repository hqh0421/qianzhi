from pathlib import Path

ROOT = Path(__file__).parents[2]
MIGRATION = ROOT / "backend" / "migrations" / "versions" / "20260803_0033_add_workspace_skill_verification.py"
FULL_BASELINES = [
    ROOT / "backend" / "sql" / "legacy_init.sql",
    ROOT / "docker" / "volumes" / "db" / "legacy_init.sql",
]
DIST_BASELINE = ROOT / "dist" / "qianzhi-stack-latest" / "volumes" / "db" / "init.sql"


def test_workspace_skill_verification_has_forward_migration() -> None:
    source = MIGRATION.read_text(encoding="utf-8")
    assert 'down_revision = "20260803_0032"' in source
    assert "ADD COLUMN IF NOT EXISTS verified_at" in source
    assert "ADD COLUMN IF NOT EXISTS verified_by" in source


def test_workspace_skill_verification_is_in_sql_baselines() -> None:
    for path in FULL_BASELINES:
        source = path.read_text(encoding="utf-8")
        assert "verified_at     TIMESTAMPTZ" in source
        assert "verified_by     VARCHAR(36)" in source
    if DIST_BASELINE.exists():
        source = DIST_BASELINE.read_text(encoding="utf-8")
        assert "ALTER TABLE IF EXISTS workspace_skills ADD COLUMN IF NOT EXISTS verified_at" in source
        assert "ALTER TABLE IF EXISTS workspace_skills ADD COLUMN IF NOT EXISTS verified_by" in source
