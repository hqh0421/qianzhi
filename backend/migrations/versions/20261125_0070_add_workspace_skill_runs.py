"""Skill Run 持久化生命周期表（模块 10 P0-2/S1）

每次 run_user_skill 落一行 running 起始记录，终态回填 error_code/时长/产物数，
使 Skill 执行"失败可定位、可查询完整生命周期"。列与
app.models.workspace_skill_run.WorkspaceSkillRun 一致。

Revision ID: 20261125_0070
Revises: 20261125_0069
"""

import sqlalchemy as sa
from alembic import op

revision = "20261125_0070"
down_revision = "20261125_0069"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workspace_skill_runs",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("workspace_id", sa.String(length=64), nullable=False),
        sa.Column("skill_id", sa.String(length=64), nullable=False),
        sa.Column("skill_name", sa.String(length=128), nullable=False),
        sa.Column("skill_version", sa.String(length=64), nullable=False),
        sa.Column("package_sha256", sa.String(length=64), nullable=False),
        sa.Column("runner_run_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=False),
        sa.Column("exit_code", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("artifact_count", sa.Integer(), nullable=False),
        sa.Column("stdout_chars", sa.Integer(), nullable=False),
        sa.Column("stderr_chars", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_workspace_skill_runs_workspace_id", "workspace_skill_runs", ["workspace_id"])
    op.create_index("ix_workspace_skill_runs_skill_id", "workspace_skill_runs", ["skill_id"])
    op.create_index("ix_workspace_skill_runs_skill_name", "workspace_skill_runs", ["skill_name"])
    op.create_index("ix_workspace_skill_runs_status", "workspace_skill_runs", ["status"])
    op.create_index("ix_workspace_skill_runs_error_code", "workspace_skill_runs", ["error_code"])


def downgrade() -> None:
    op.drop_index("ix_workspace_skill_runs_error_code", table_name="workspace_skill_runs")
    op.drop_index("ix_workspace_skill_runs_status", table_name="workspace_skill_runs")
    op.drop_index("ix_workspace_skill_runs_skill_name", table_name="workspace_skill_runs")
    op.drop_index("ix_workspace_skill_runs_skill_id", table_name="workspace_skill_runs")
    op.drop_index("ix_workspace_skill_runs_workspace_id", table_name="workspace_skill_runs")
    op.drop_table("workspace_skill_runs")
