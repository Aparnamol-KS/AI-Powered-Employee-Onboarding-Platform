"""Add explicit audiences for managed company documents."""

from alembic import op
import sqlalchemy as sa

revision = "0008_document_visibility"
down_revision = "0007_plan_approval_idempotency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("company_documents", sa.Column("visibility", sa.String(16)))
    op.create_check_constraint(
        "ck_company_documents_visibility",
        "company_documents",
        "visibility IN ('company', 'management', 'admin')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_company_documents_visibility", "company_documents", type_="check"
    )
    op.drop_column("company_documents", "visibility")
