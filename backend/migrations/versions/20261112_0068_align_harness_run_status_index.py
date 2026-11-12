"""align harness experiment run status index with the model

Revision ID: 20261112_0068
Revises: 20261111_0067

0064 建了两个索引：单列 ``ix_harness_experiment_runs_status``（status）和
复合 ``ix_harness_experiment_runs_status_2``（experiment_id, status）。模型
声明的是复合 ``ix_harness_experiment_runs_status``（experiment_id, status），
两者名字与列都对不上，``alembic check`` 因此报漂移：

    remove_index ix_harness_experiment_runs_status (status)
    add_index    ix_harness_experiment_runs_status (experiment_id, status)

后果不是"少一个索引"：compose 的 migrations 服务跑 ``alembic check``，
非零退出会挡住 backend 启动；线上 ``deploy-v2-remote.sh`` 只跑 upgrade，
所以线上能起来但库里留着一个低基数的冗余单列索引。

这里不删历史迁移（0064 可能已在生产执行），只补一条对齐迁移：把单列
索引和 ``_status_2`` 一起删掉，用模型期望的名字与列重建。
"""

from alembic import op

revision = "20261112_0068"
down_revision = "20261111_0067"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index("ix_harness_experiment_runs_status", table_name="harness_experiment_runs")
    op.drop_index("ix_harness_experiment_runs_status_2", table_name="harness_experiment_runs")
    op.create_index(
        "ix_harness_experiment_runs_status", "harness_experiment_runs", ["experiment_id", "status"]
    )


def downgrade() -> None:
    op.drop_index("ix_harness_experiment_runs_status", table_name="harness_experiment_runs")
    op.create_index("ix_harness_experiment_runs_status", "harness_experiment_runs", ["status"])
    op.create_index(
        "ix_harness_experiment_runs_status_2", "harness_experiment_runs", ["experiment_id", "status"]
    )
