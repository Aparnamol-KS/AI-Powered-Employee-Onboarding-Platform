from datetime import timezone

from sqlalchemy import Boolean, DateTime, Integer, String

from backend.app.database import Base
from backend.app.models import Employee


def test_employee_registers_with_shared_metadata() -> None:
    assert issubclass(Employee, Base)
    assert Base.metadata.tables["employees"] is Employee.__table__


def test_employee_columns_and_constraints() -> None:
    columns = Employee.__table__.columns

    assert columns["id"].primary_key
    assert columns["id"].autoincrement is True
    assert isinstance(columns["id"].type, Integer)

    for field in ("name", "email", "department", "role", "is_active", "created_at"):
        assert columns[field].nullable is False

    for field in ("name", "email", "department", "role"):
        assert isinstance(columns[field].type, String)

    assert columns["email"].unique is True
    assert isinstance(columns["is_active"].type, Boolean)
    assert columns["is_active"].default.arg is True

    assert isinstance(columns["created_at"].type, DateTime)
    assert columns["created_at"].type.timezone is True
    created_at_default = columns["created_at"].default.arg(None)
    assert created_at_default.tzinfo is timezone.utc
