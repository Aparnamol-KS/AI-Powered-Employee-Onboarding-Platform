from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from backend.app.database import Base

if TYPE_CHECKING:
    from backend.app.models.employee import Employee
    from backend.app.models.user import User


ACTIVE_INVITATION_PREDICATE = text("used_at IS NULL AND revoked_at IS NULL")


class Invitation(Base):
    __tablename__ = "invitations"
    __table_args__ = (
        CheckConstraint(
            "role IN ('employee', 'manager', 'admin')",
            name="ck_invitations_role_allowed",
        ),
        CheckConstraint(
            "email = lower(trim(email))",
            name="ck_invitations_email_normalized",
        ),
        UniqueConstraint("token_hash", name="uq_invitations_token_hash"),
        Index(
            "ix_invitations_email",
            "email",
        ),
        Index(
            "uq_invitations_email_active",
            "email",
            unique=True,
            postgresql_where=ACTIVE_INVITATION_PREDICATE,
            sqlite_where=ACTIVE_INVITATION_PREDICATE,
        ),
        Index("ix_invitations_employee_id", "employee_id"),
        Index("ix_invitations_created_by_user_id", "created_by_user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    employee_id: Mapped[int | None] = mapped_column(
        ForeignKey("employees.id", name="fk_invitations_employee_id_employees"),
        nullable=True,
    )
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_invitations_created_by_user_id_users"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    employee: Mapped[Employee | None] = relationship("Employee")
    created_by: Mapped[User | None] = relationship(
        "User",
        back_populates="created_invitations",
        foreign_keys=[created_by_user_id],
    )

    @validates("email")
    def normalize_email(self, key: str, value: str) -> str:
        return value.strip().lower()
