from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from backend.app.database import Base

if TYPE_CHECKING:
    from backend.app.models.employee import Employee
    from backend.app.models.invitation import Invitation
    from backend.app.models.manager_assignment import ManagerAssignment
    from backend.app.models.user_session import UserSession


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('employee', 'manager', 'admin')",
            name="ck_users_role_allowed",
        ),
        CheckConstraint(
            "email = lower(trim(email))",
            name="ck_users_email_normalized",
        ),
        UniqueConstraint("email", name="uq_users_email"),
        UniqueConstraint("employee_id", name="uq_users_employee_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    employee_id: Mapped[int | None] = mapped_column(
        ForeignKey("employees.id", name="fk_users_employee_id_employees"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    employee: Mapped[Employee | None] = relationship("Employee", uselist=False)
    sessions: Mapped[list[UserSession]] = relationship(
        "UserSession",
        back_populates="user",
    )
    created_invitations: Mapped[list[Invitation]] = relationship(
        "Invitation",
        back_populates="created_by",
        foreign_keys="Invitation.created_by_user_id",
    )
    manager_assignments: Mapped[list[ManagerAssignment]] = relationship(
        "ManagerAssignment",
        back_populates="manager",
        foreign_keys="ManagerAssignment.manager_user_id",
    )

    @validates("email")
    def normalize_email(self, key: str, value: str) -> str:
        return value.strip().lower()
