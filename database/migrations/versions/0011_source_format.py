"""Retain the parser format so each citation opens the right original passage."""
import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade():
    """All documents stored before multi-format import were PDFs."""
    op.add_column("pdf_sources", sa.Column("source_format", sa.String(4), nullable=False, server_default="pdf"))


def downgrade():
    """Remove format metadata when reverting to PDF-only storage."""
    op.drop_column("pdf_sources", "source_format")
