from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base

if TYPE_CHECKING:
    from backend.app.models.onboarding_template import OnboardingTemplate
    from backend.app.models.onboarding_plan import OnboardingPlan


class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    email: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    department: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[str] = mapped_column(String, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    template_id: Mapped[int | None] = mapped_column(
        ForeignKey("onboarding_templates.id", name="fk_employees_template_id_onboarding_templates"),
        nullable=True,
        index=True,
    )

    onboarding_template: Mapped["OnboardingTemplate | None"] = relationship(
        "OnboardingTemplate",
        back_populates="employees",
    )

    onboarding_plans: Mapped[list["OnboardingPlan"]] = relationship(
        "OnboardingPlan",
        back_populates="employee",
    )
