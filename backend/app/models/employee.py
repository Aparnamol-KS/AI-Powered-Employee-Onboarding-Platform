from __future__ import annotations

from datetime import date, datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base

if TYPE_CHECKING:
    from backend.app.models.onboarding_template import OnboardingTemplate
    from backend.app.models.onboarding_plan import OnboardingPlan


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = (
        CheckConstraint(
            "experience_level IS NULL OR experience_level IN "
            "('Fresher', '0-1 years', '1-3 years', '3-5 years', '5+ years')",
            name="ck_employees_experience_level_allowed",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    email: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    department: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[str] = mapped_column(String, nullable=False)
    experience_level: Mapped[str | None] = mapped_column(String(30), nullable=True)
    previous_experience: Mapped[str | None] = mapped_column(Text, nullable=True)
    technical_skills: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    technology_stack: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    joining_date: Mapped[date | None] = mapped_column(Date, nullable=True)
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
