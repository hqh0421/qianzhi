from pathlib import Path


ROOT = Path(__file__).parents[2]
MIGRATION = ROOT / "backend" / "migrations" / "versions" / "20260811_0046_add_workspace_agents.py"
CONTAINER_INIT = ROOT / "dist" / "qianzhi-stack-latest" / "volumes" / "db" / "init.sql"


def test_workspace_agents_schema_is_kept_in_migration_and_container_init():
    migration = MIGRATION.read_text(encoding="utf-8")
    container_init = CONTAINER_INIT.read_text(encoding="utf-8")
    required = (
        "workspace_agents",
        "uq_workspace_agents_workspace_name",
        "ix_workspace_agents_workspace_id",
        "ix_workspace_agents_status",
        "published_snapshot",
        "schema_version",
        "workspace_agent_revisions",
        "uq_workspace_agent_revision",
        "ix_workspace_agent_revisions_agent_id",
        "workspace_agent_bindings",
        "uq_workspace_agent_binding",
        "ix_workspace_agent_bindings_workspace_id",
    )
    for fragment in required:
        assert fragment in migration, f"migration missing {fragment}"
        assert fragment in container_init, f"container init missing {fragment}"
