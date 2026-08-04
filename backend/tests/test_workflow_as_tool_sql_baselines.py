from pathlib import Path

ROOT = Path(__file__).parents[2]
SQL_BASELINES = [
    ROOT / "backend" / "sql" / "legacy_init.sql",
    ROOT / "docker" / "volumes" / "db" / "legacy_init.sql",
]
DIST_INIT_SQL = ROOT / "dist" / "qianzhi-stack-latest" / "volumes" / "db" / "init.sql"
RUN_HASH_MIGRATION = ROOT / "backend" / "migrations" / "versions" / "20260803_0031_add_workflow_run_hash.py"
RUN_SCOPE_MIGRATION = ROOT / "backend" / "migrations" / "versions" / "20260803_0034_add_workflow_run_target_node.py"
if DIST_INIT_SQL.exists():
    SQL_BASELINES.append(DIST_INIT_SQL)


def test_workflow_as_tool_schema_is_present_in_sql_baselines():
    required_fragments = (
        "CREATE TABLE IF NOT EXISTS workflow_tools",
        "CREATE TABLE IF NOT EXISTS workflow_tool_revisions",
        "uq_workflow_tool_workspace_key",
        "uq_workflow_tool_workspace_workflow",
        "uq_workflow_tool_revision_version",
        "fk_workflow_tools_active_revision",
        "ix_workflow_tools_workspace_id",
        "ix_workflow_tools_source_workflow_id",
        "ix_workflow_tool_revisions_workflow_tool_id",
        "workflow_hash   VARCHAR(64)",
        "ix_workflow_runs_workflow_hash",
        "target_node_id  VARCHAR(128)",
        "ix_workflow_runs_target_node_id",
    )
    for path in SQL_BASELINES:
        source = path.read_text(encoding="utf-8")
        for fragment in required_fragments:
            assert fragment in source, f"{path} missing {fragment}"
        assert source.index("CREATE TABLE IF NOT EXISTS workflow_tools") < source.index(
            "CREATE TABLE IF NOT EXISTS workflow_tool_revisions"
        )
        assert source.index("CREATE TABLE IF NOT EXISTS workflow_tool_revisions") < source.index(
            "ADD CONSTRAINT fk_workflow_tools_active_revision"
        )


def test_workflow_run_hash_has_forward_repair_migration():
    source = RUN_HASH_MIGRATION.read_text(encoding="utf-8")
    assert 'down_revision = "20260803_0030"' in source
    assert "ADD COLUMN IF NOT EXISTS workflow_hash" in source
    assert "CREATE INDEX IF NOT EXISTS ix_workflow_runs_workflow_hash" in source


def test_workflow_run_scope_has_forward_migration():
    source = RUN_SCOPE_MIGRATION.read_text(encoding="utf-8")
    assert 'revision = "20260803_0034"' in source
    assert 'down_revision = "20260803_0033"' in source
    assert "ADD COLUMN IF NOT EXISTS target_node_id" in source
    assert "CREATE INDEX IF NOT EXISTS ix_workflow_runs_target_node_id" in source
