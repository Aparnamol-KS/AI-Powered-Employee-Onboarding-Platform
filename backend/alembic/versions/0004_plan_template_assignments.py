"""Record the template assigned to each generated onboarding plan.

Revision ID: 0004_plan_template_assignments
Revises: 0003_onboarding_templates
Create Date: 2026-12-04
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0004_plan_template_assignments"
down_revision: str | Sequence[str] | None = "0003_onboarding_templates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "onboarding_plans",
        sa.Column("template_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        "ix_onboarding_plans_template_id",
        "onboarding_plans",
        ["template_id"],
    )
    op.create_foreign_key(
        "fk_onboarding_plans_template_id_onboarding_templates",
        "onboarding_plans",
        "onboarding_templates",
        ["template_id"],
        ["id"],
    )
    op.create_unique_constraint(
        "uq_onboarding_plans_employee_template",
        "onboarding_plans",
        ["employee_id", "template_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_onboarding_plans_employee_template",
        "onboarding_plans",
        type_="unique",
    )
    op.drop_constraint(
        "fk_onboarding_plans_template_id_onboarding_templates",
        "onboarding_plans",
        type_="foreignkey",
    )
    op.drop_index("ix_onboarding_plans_template_id", table_name="onboarding_plans")
    op.drop_column("onboarding_plans", "template_id")
