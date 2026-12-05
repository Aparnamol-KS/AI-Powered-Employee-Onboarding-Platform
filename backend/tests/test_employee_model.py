from datetime import timezone

from sqlalchemy import Boolean, Date, DateTime, Integer, JSON, String, Text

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
    assert columns["experience_level"].nullable is True
    assert columns["previous_experience"].nullable is True
    assert columns["technical_skills"].nullable is True
    assert columns["technology_stack"].nullable is True
    assert columns["joining_date"].nullable is True
    assert isinstance(columns["experience_level"].type, String)
    assert isinstance(columns["previous_experience"].type, Text)
    assert isinstance(columns["technical_skills"].type, JSON)
    assert isinstance(columns["technology_stack"].type, JSON)
    assert isinstance(columns["joining_date"].type, Date)
    assert "ck_employees_experience_level_allowed" in {
        constraint.name for constraint in Employee.__table__.constraints
    }
    assert isinstance(columns["is_active"].type, Boolean)
    assert columns["is_active"].default.arg is True

    assert isinstance(columns["created_at"].type, DateTime)
    assert columns["created_at"].type.timezone is True
    created_at_default = columns["created_at"].default.arg(None)
    assert created_at_default.tzinfo is timezone.utc
