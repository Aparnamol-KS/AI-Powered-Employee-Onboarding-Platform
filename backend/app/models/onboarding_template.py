from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base

if TYPE_CHECKING:
    from backend.app.models.employee import Employee


class OnboardingTemplate(Base):
    __tablename__ = "onboarding_templates"
    __table_args__ = (
        UniqueConstraint("code", name="uq_onboarding_templates_code"),
        UniqueConstraint(
            "department",
            "role",
            name="uq_onboarding_templates_department_role",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    department: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    tasks: Mapped[list[OnboardingTemplateTask]] = relationship(
        "OnboardingTemplateTask",
        back_populates="template",
        order_by=lambda: (
            OnboardingTemplateTask.position,
            OnboardingTemplateTask.id,
        ),
    )
    employees: Mapped[list[Employee]] = relationship(
        "Employee",
        back_populates="onboarding_template",
    )


class OnboardingTemplateTask(Base):
    __tablename__ = "onboarding_template_tasks"
    __table_args__ = (
        UniqueConstraint(
            "template_id",
            "key",
            name="uq_onboarding_template_tasks_template_key",
        ),
        UniqueConstraint(
            "template_id",
            "position",
            name="uq_onboarding_template_tasks_template_position",
        ),
        UniqueConstraint(
            "id",
            "template_id",
            name="uq_onboarding_template_tasks_id_template",
        ),
        ForeignKeyConstraint(
            ["depends_on_task_id", "template_id"],
            ["onboarding_template_tasks.id", "onboarding_template_tasks.template_id"],
            name="fk_onboarding_template_tasks_prerequisite_same_template",
        ),
        CheckConstraint(
            "position > 0",
            name="ck_onboarding_template_tasks_position_positive",
        ),
        CheckConstraint(
            "depends_on_task_id IS NULL OR depends_on_task_id != id",
            name="ck_onboarding_template_tasks_no_self_dependency",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    template_id: Mapped[int] = mapped_column(
        ForeignKey("onboarding_templates.id", name="fk_onboarding_template_tasks_template_id"),
        nullable=False,
    )
    key: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    depends_on_task_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    template: Mapped[OnboardingTemplate] = relationship(
        "OnboardingTemplate",
        back_populates="tasks",
        foreign_keys=[template_id],
    )
    prerequisite: Mapped[OnboardingTemplateTask | None] = relationship(
        "OnboardingTemplateTask",
        primaryjoin=lambda: OnboardingTemplateTask.depends_on_task_id
        == OnboardingTemplateTask.id,
        remote_side=lambda: [OnboardingTemplateTask.id],
        foreign_keys=lambda: [OnboardingTemplateTask.depends_on_task_id],
    )
