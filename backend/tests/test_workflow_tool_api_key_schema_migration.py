from pathlib import Path

from app.models.workflow_schedule import WorkflowSchedule

MIGRATION = Path("migrations/versions/20260810_0045_reapply_workflow_tool_api_key_schema.py")


def test_forward_repair_migration_closes_api_key_schema_drift() -> None:
    source = MIGRATION.read_text(encoding="utf-8")

    assert 'revision = "20260810_0045"' in source
    assert 'down_revision = "20260810_0044"' in source
    assert source.count('"workflow_tool_api_keys"') >= 4
    assert '"created_at"' in source and '"updated_at"' in source
    assert "nullable=False" in source
    assert '"ix_workflow_tool_api_keys_key_prefix"' in source


def test_workflow_schedule_model_keeps_source_node_uniqueness_constraint() -> None:
    constraint_names = {constraint.name for constraint in WorkflowSchedule.__table__.constraints}

    assert "uq_workflow_schedules_workflow_source_node" in constraint_names
