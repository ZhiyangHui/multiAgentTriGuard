"""Retain the identity of each actual batch execution independently of queue delivery."""
import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    """Create a claim ledger. Historical counters alone cannot identify a worker attempt."""
    op.create_table(
        "batch_attempts",
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("tasks.id"), primary_key=True),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("slot", sa.Integer(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["plan_id", "slot"], ["batch_slots.plan_id", "batch_slots.number"]),
        sa.UniqueConstraint("plan_id", "slot", "ordinal"),
    )


def downgrade():
    """Remove the claim index while leaving the original host events in each task."""
    op.drop_table("batch_attempts")
