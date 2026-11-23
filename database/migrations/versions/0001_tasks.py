# Revision 0001 gives task events a stable per-task sequence for replay.
"""Initial task/event storage and vector extension."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    """启用向量扩展并创建任务、事件表及约束。

    Enable the vector extension and create task/event tables and constraints.
    """
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "tasks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner", sa.String(80), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("document", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("error_code", sa.String(80), nullable=True),
        sa.Column("event_sequence", sa.Integer(), nullable=False),
    )
    op.create_index("ix_tasks_owner", "tasks", ["owner"])
    op.create_index("ix_tasks_status", "tasks", ["status"])
    op.create_table(
        "task_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "task_id", sa.Uuid(), sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        # A reconnect cursor is meaningful only when a sequence identifies one event within its task.
        sa.UniqueConstraint("task_id", "sequence"),
    )
    op.create_index("ix_task_events_task_id", "task_events", ["task_id"])


def downgrade():
    """撤销本次业务表，保留可能被其他应用使用的向量扩展。

    Remove these tables while preserving the potentially shared vector extension.
    """
    # Drop the referencing table before the tasks it points to.
    op.drop_table("task_events")
    op.drop_table("tasks")
    # 保留扩展，避免影响同一数据库中的其他使用者。 / Keep the extension: other applications may depend on it.
