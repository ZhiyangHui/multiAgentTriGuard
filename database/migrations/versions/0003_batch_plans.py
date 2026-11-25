# Persist comparison plans independently of live tasks and their event histories.
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    """Store the exact case manifest alongside the reviewed plan snapshot."""
    op.create_table(
        "batch_plans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner", sa.String(80), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
    )


def downgrade():
    """Remove saved plans while preserving independent task records."""
    op.drop_table("batch_plans")
