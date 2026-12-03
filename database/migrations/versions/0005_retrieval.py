"""Store immutable case-scoped retrieval snapshots and exact source spans."""
import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    """Use the extension installed in 0001 for an exact, scope-filtered cosine search."""
    op.create_table(
        "retrieval_cases",
        sa.Column("case_id", sa.Text, primary_key=True),
        sa.Column("version", sa.Text, primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False, unique=True),
    )
    op.create_table(
        "retrieval_chunks",
        sa.Column("case_digest", sa.String(64), sa.ForeignKey("retrieval_cases.digest"), primary_key=True),
        sa.Column("source_number", sa.Integer, primary_key=True),
        sa.Column("chunk_number", sa.Integer, primary_key=True),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("start_offset", sa.Integer, nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("embedding", Vector(256), nullable=False),
    )


def downgrade():
    """Remove only the retrieval index; the original case bindings remain available."""
    op.drop_table("retrieval_chunks")
    op.drop_table("retrieval_cases")
