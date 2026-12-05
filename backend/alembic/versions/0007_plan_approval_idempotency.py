"""Add idempotency fields for AI onboarding-plan approvals.

Revision ID: 0007_plan_approval_idempotency
Revises: 0006_employee_profile_fields
Create Date: 2026-12-04
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0007_plan_approval_idempotency"
down_revision: str | Sequence[str] | None = "0006_employee_profile_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "onboarding_plans",
        sa.Column("approval_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.add_column(
        "onboarding_plans",
        sa.Column("approval_fingerprint", sa.String(length=64), nullable=True),
    )
    op.create_unique_constraint(
        "uq_onboarding_plans_approval_id",
        "onboarding_plans",
        ["approval_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_onboarding_plans_approval_id",
        "onboarding_plans",
        type_="unique",
    )
    op.drop_column("onboarding_plans", "approval_fingerprint")
    op.drop_column("onboarding_plans", "approval_id")
