"""Persist frozen approvals and independently countable local inbox receipts."""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    """The receipt primary key enforces one local delivery per approved request."""
    op.create_table(
        "local_delivery_approvals",
        sa.Column("request_id", sa.Uuid(), primary_key=True),
        sa.Column("principal", sa.Text(), nullable=False),
        sa.Column("target", sa.Text(), nullable=False),
        sa.Column("room", sa.Integer(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "local_inbox_receipts",
        sa.Column("request_id", sa.Uuid(), sa.ForeignKey("local_delivery_approvals.request_id"), primary_key=True),
        sa.Column("target", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    """Remove only the local simulation tables in dependency order."""
    op.drop_table("local_inbox_receipts")
    op.drop_table("local_delivery_approvals")
