from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base

if TYPE_CHECKING:
    from backend.app.models.employee import Employee
    from backend.app.models.task import Task


class OnboardingPlan(Base):
    __tablename__ = "onboarding_plans"
    __table_args__ = (
        UniqueConstraint(
            "employee_id",
            "template_id",
            name="uq_onboarding_plans_employee_template",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String, nullable=False)
    template_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "onboarding_templates.id",
            name="fk_onboarding_plans_template_id_onboarding_templates",
        ),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    employee: Mapped["Employee"] = relationship(
        "Employee",
        back_populates="onboarding_plans",
    )
    tasks: Mapped[list["Task"]] = relationship(
        "Task",
        back_populates="plan",
        order_by="Task.position",
    )
