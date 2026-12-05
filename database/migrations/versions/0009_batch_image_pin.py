"""Store a batch's Docker image identity and the host event that first reserved it."""
import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    """Leave historical batches unpinned; a startup observation cannot prove a prior reservation."""
    op.add_column("batch_plans", sa.Column("image_pin", sa.JSON(), nullable=True))


def downgrade():
    """Remove the batch-level index while retaining the original task events."""
    op.drop_column("batch_plans", "image_pin")
