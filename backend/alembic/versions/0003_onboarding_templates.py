"""Add database-backed onboarding templates.

Revision ID: 0003_onboarding_templates
Revises: 0002_authentication_tables
Create Date: 2026-12-02
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0003_onboarding_templates"
down_revision: str | Sequence[str] | None = "0002_authentication_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "onboarding_templates",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("department", sa.String(length=120), nullable=False),
        sa.Column("role", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_onboarding_templates_code"),
        sa.UniqueConstraint(
            "department",
            "role",
            name="uq_onboarding_templates_department_role",
        ),
    )
    op.create_table(
        "onboarding_template_tasks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("template_id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("depends_on_task_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "position > 0",
            name="ck_onboarding_template_tasks_position_positive",
        ),
        sa.CheckConstraint(
            "depends_on_task_id IS NULL OR depends_on_task_id != id",
            name="ck_onboarding_template_tasks_no_self_dependency",
        ),
        sa.ForeignKeyConstraint(
            ["template_id"],
            ["onboarding_templates.id"],
            name="fk_onboarding_template_tasks_template_id",
        ),
        sa.ForeignKeyConstraint(
            ["depends_on_task_id", "template_id"],
            ["onboarding_template_tasks.id", "onboarding_template_tasks.template_id"],
            name="fk_onboarding_template_tasks_prerequisite_same_template",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "template_id",
            "key",
            name="uq_onboarding_template_tasks_template_key",
        ),
        sa.UniqueConstraint(
            "template_id",
            "position",
            name="uq_onboarding_template_tasks_template_position",
        ),
        sa.UniqueConstraint(
            "id",
            "template_id",
            name="uq_onboarding_template_tasks_id_template",
        ),
    )
    op.add_column("employees", sa.Column("template_id", sa.Integer(), nullable=True))
    op.create_index("ix_employees_template_id", "employees", ["template_id"])
    op.create_foreign_key(
        "fk_employees_template_id_onboarding_templates",
        "employees",
        "onboarding_templates",
        ["template_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_employees_template_id_onboarding_templates",
        "employees",
        type_="foreignkey",
    )
    op.drop_index("ix_employees_template_id", table_name="employees")
    op.drop_column("employees", "template_id")
    op.drop_table("onboarding_template_tasks")
    op.drop_table("onboarding_templates")
