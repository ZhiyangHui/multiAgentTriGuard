# Attach execution evidence to existing frozen plans when a slot is first submitted.
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    """Leave existing plans untouched until their owner explicitly starts execution."""
    op.create_table(
        "batch_slots",
        sa.Column("plan_id", sa.Uuid(), sa.ForeignKey("batch_plans.id"), primary_key=True),
        sa.Column("number", sa.Integer(), primary_key=True),
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("tasks.id"), nullable=False, unique=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("calls_started", sa.Integer(), nullable=False),
        sa.Column("pending_call", sa.String(64), nullable=True),
    )


def downgrade():
    """Drop batch associations while preserving independent tasks and their event histories."""
    op.drop_table("batch_slots")
