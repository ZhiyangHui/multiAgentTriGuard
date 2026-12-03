"""Track the next delivery check for explicitly started experiments."""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    """Leave historical tasks and saved plans dormant when the migration is applied."""
    for table in ("tasks", "batch_plans"):
        op.add_column(table, sa.Column("recovery_at", sa.DateTime(timezone=True), nullable=True))
        op.create_index(f"ix_{table}_recovery_at", table, ["recovery_at"])

    op.create_table(
        "task_launches",
        sa.Column("owner", sa.String(80), primary_key=True),
        sa.Column("key", sa.Uuid(), primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False),
    )


def downgrade():
    """Remove scheduling deadlines while retaining task histories and frozen plans."""
    op.drop_table("task_launches")
    for table in ("batch_plans", "tasks"):
        op.drop_index(f"ix_{table}_recovery_at", table_name=table)
        op.drop_column(table, "recovery_at")
