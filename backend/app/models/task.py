from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base
from backend.app.models.onboarding_plan import OnboardingPlan


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        UniqueConstraint("id", "plan_id", name="uq_tasks_id_plan_id"),
        ForeignKeyConstraint(
            ["depends_on_task_id", "plan_id"],
            ["tasks.id", "tasks.plan_id"],
            name="fk_tasks_prerequisite_same_plan",
        ),
        CheckConstraint(
            "status IN ('pending', 'completed')",
            name="ck_tasks_status_allowed",
        ),
        CheckConstraint(
            "depends_on_task_id IS NULL OR depends_on_task_id != id",
            name="ck_tasks_no_self_dependency",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("onboarding_plans.id"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending")
    depends_on_task_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    plan: Mapped[OnboardingPlan] = relationship(back_populates="tasks")
    prerequisite: Mapped[Task | None] = relationship(
        back_populates="dependents",
        primaryjoin=lambda: Task.depends_on_task_id == Task.id,
        remote_side=lambda: [Task.id],
        foreign_keys=lambda: [Task.depends_on_task_id],
    )
    dependents: Mapped[list[Task]] = relationship(
        back_populates="prerequisite",
        foreign_keys=lambda: [Task.depends_on_task_id],
    )
