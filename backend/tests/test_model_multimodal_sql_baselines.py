from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CANONICAL_BASELINES = (
    ROOT / "backend" / "sql" / "legacy_init.sql",
    ROOT / "docker" / "volumes" / "db" / "legacy_init.sql",
)
DIST_BASELINE = ROOT / "dist" / "qianzhi-stack-latest" / "volumes" / "db" / "init.sql"


def test_model_multimodal_column_is_present_in_database_initializers():
    for path in CANONICAL_BASELINES:
        sql = path.read_text(encoding="utf-8")
        assert "multimodal_enabled" in sql, path
        assert (
            "ADD COLUMN IF NOT EXISTS multimodal_enabled BOOLEAN NOT NULL DEFAULT false" in sql
        ), path

    if DIST_BASELINE.exists():
        assert "multimodal_enabled" in DIST_BASELINE.read_text(encoding="utf-8")
