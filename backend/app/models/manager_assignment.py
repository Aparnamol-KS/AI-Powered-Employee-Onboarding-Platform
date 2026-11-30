from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base

if TYPE_CHECKING:
    from backend.app.models.employee import Employee
    from backend.app.models.user import User


class ManagerAssignment(Base):
    __tablename__ = "manager_assignments"
    __table_args__ = (
        UniqueConstraint(
            "manager_user_id",
            "employee_id",
            name="uq_manager_assignments_manager_employee",
        ),
        Index("ix_manager_assignments_employee_id", "employee_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    manager_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_manager_assignments_manager_user_id_users"),
        nullable=False,
    )
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", name="fk_manager_assignments_employee_id_employees"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    manager: Mapped[User] = relationship(
        "User",
        back_populates="manager_assignments",
        foreign_keys=[manager_user_id],
    )
    employee: Mapped[Employee] = relationship("Employee")
