"""Add administrator-managed company documents.

Revision ID: 0005_company_documents
Revises: 0004_plan_template_assignments
Create Date: 2026-12-04
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0005_company_documents"
down_revision: str | Sequence[str] | None = "0004_plan_template_assignments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "company_documents",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("document_name", sa.String(length=255), nullable=False),
        sa.Column("normalized_name", sa.String(length=255), nullable=False),
        sa.Column("file_key", sa.String(length=80), nullable=True),
        sa.Column("media_type", sa.String(length=120), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('processing', 'completed', 'failed')",
            name="ck_company_documents_status_allowed",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("file_key", name="uq_company_documents_file_key"),
        sa.UniqueConstraint(
            "normalized_name",
            name="uq_company_documents_normalized_name",
        ),
    )


def downgrade() -> None:
    op.drop_table("company_documents")
