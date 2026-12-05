"""Add admin-managed employee profile fields.

Revision ID: 0006_employee_profile_fields
Revises: 0005_company_documents
Create Date: 2026-12-04
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0006_employee_profile_fields"
down_revision: str | Sequence[str] | None = "0005_company_documents"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "employees",
        sa.Column("experience_level", sa.String(length=30), nullable=True),
    )
    op.add_column(
        "employees",
        sa.Column("previous_experience", sa.Text(), nullable=True),
    )
    op.add_column(
        "employees",
        sa.Column("technical_skills", sa.JSON(), nullable=True),
    )
    op.add_column(
        "employees",
        sa.Column("technology_stack", sa.JSON(), nullable=True),
    )
    op.add_column(
        "employees",
        sa.Column("joining_date", sa.Date(), nullable=True),
    )
    op.create_check_constraint(
        "ck_employees_experience_level_allowed",
        "employees",
        "experience_level IS NULL OR experience_level IN "
        "('Fresher', '0-1 years', '1-3 years', '3-5 years', '5+ years')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_employees_experience_level_allowed",
        "employees",
        type_="check",
    )
    op.drop_column("employees", "joining_date")
    op.drop_column("employees", "technology_stack")
    op.drop_column("employees", "technical_skills")
    op.drop_column("employees", "previous_experience")
    op.drop_column("employees", "experience_level")
