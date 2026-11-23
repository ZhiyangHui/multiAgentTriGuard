# Pin manifest and case revision labels to content digests across runs.
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    """Create the small revision registry without changing historical tasks."""
    op.create_table(
        "experiment_versions",
        sa.Column("key", sa.String(256), primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False),
    )


def downgrade():
    """Remove the version registry; run snapshots remain in task events."""
    op.drop_table("experiment_versions")

