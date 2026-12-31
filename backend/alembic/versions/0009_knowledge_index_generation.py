"""Store the committed knowledge index generation."""

from alembic import op
import sqlalchemy as sa

revision = "0009_knowledge_index_generation"
down_revision = "0008_document_visibility"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_index_generation",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("snapshot_name", sa.String(80), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_knowledge_index_singleton"),
    )


def downgrade() -> None:
    op.drop_table("knowledge_index_generation")
