"""Keep original PDFs and extracted pages together for later source verification."""
import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    """Create immutable uploads; runs bind their IDs before dispatch."""
    op.create_table(
        "pdf_sources", sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner", sa.String(80), nullable=False),
        sa.Column("filename", sa.String(180), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("body", sa.LargeBinary(), nullable=False),
        sa.Column("pages", sa.JSON(), nullable=False),
    )


def downgrade():
    """Remove the source archive."""
    op.drop_table("pdf_sources")
