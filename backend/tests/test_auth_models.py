from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as OrmSession
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateIndex

from backend.app.database import Base
from backend.app.models import (
    Employee,
    Invitation,
    ManagerAssignment,
    User,
    UserSession,
)


@pytest.fixture
def db_session():
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(test_engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=test_engine)
    with OrmSession(test_engine) as session:
        yield session
    test_engine.dispose()


def make_employee(db: OrmSession, email: str) -> Employee:
    employee = Employee(
        name="Test Employee",
        email=email,
        department="Engineering",
        role="Developer",
    )
    db.add(employee)
    db.flush()
    return employee


def make_user(
    db: OrmSession,
    email: str,
    role: str = "employee",
    employee_id: int | None = None,
) -> User:
    user = User(
        email=email,
        password_hash="test-password-hash",
        role=role,
        employee_id=employee_id,
    )
    db.add(user)
    db.flush()
    return user


def test_user_normalizes_email_and_applies_defaults(db_session: OrmSession) -> None:
    user = make_user(db_session, "  Person@Example.COM  ")

    assert user.email == "person@example.com"
    assert user.is_active is True
    assert isinstance(user.created_at, datetime)
    assert User.__table__.c.created_at.type.timezone is True


@pytest.mark.parametrize("role", ["employee", "manager", "admin"])
def test_user_accepts_allowed_roles(db_session: OrmSession, role: str) -> None:
    user = make_user(db_session, f"{role}@example.com", role=role)

    assert user.role == role


def test_user_rejects_invalid_role(db_session: OrmSession) -> None:
    db_session.add(
        User(email="invalid@example.com", password_hash="hash", role="owner")
    )

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_user_email_is_unique_after_normalization(db_session: OrmSession) -> None:
    make_user(db_session, "person@example.com")
    db_session.add(
        User(email=" PERSON@example.com ", password_hash="hash", role="employee")
    )

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_user_employee_link_is_nullable_and_unique(db_session: OrmSession) -> None:
    employee = make_employee(db_session, "employee@example.com")
    manager_employee = make_employee(db_session, "manager-employee@example.com")
    admin = make_user(db_session, "admin@example.com", role="admin")
    second_admin = make_user(db_session, "second-admin@example.com", role="admin")
    linked_user = make_user(
        db_session,
        "linked@example.com",
        employee_id=employee.id,
    )
    linked_manager = make_user(
        db_session,
        "linked-manager@example.com",
        role="manager",
        employee_id=manager_employee.id,
    )

    assert admin.employee_id is None
    assert second_admin.employee_id is None
    assert linked_user.employee_id == employee.id
    assert linked_manager.employee_id == manager_employee.id

    db_session.add(
        User(
            email="duplicate-link@example.com",
            password_hash="hash",
            role="employee",
            employee_id=employee.id,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_user_employee_foreign_key_requires_existing_employee(
    db_session: OrmSession,
) -> None:
    db_session.add(
        User(
            email="unlinked@example.com",
            password_hash="hash",
            role="employee",
            employee_id=9876,
        )
    )

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_session_has_user_relationship_and_unique_token_hash(
    db_session: OrmSession,
) -> None:
    user = make_user(db_session, "session@example.com")
    now = datetime.now(timezone.utc)
    session = UserSession(
        user_id=user.id,
        token_hash="hash-one",
        expires_at=now + timedelta(days=7),
    )
    db_session.add(session)
    db_session.flush()

    assert session.user.id == user.id
    assert isinstance(session.last_seen_at, datetime)
    assert UserSession.__table__.c.last_seen_at.type.timezone is True

    db_session.add(
        UserSession(
            user_id=user.id,
            token_hash="hash-one",
            expires_at=now + timedelta(days=7),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_session_requires_existing_user(db_session: OrmSession) -> None:
    db_session.add(
        UserSession(
            user_id=9876,
            token_hash="orphan-session",
            expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        )
    )

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_invitation_normalizes_email_and_enforces_unique_token(
    db_session: OrmSession,
) -> None:
    invitation = Invitation(
        email=" INVITEE@Example.COM ",
        role="employee",
        token_hash="invite-hash",
        expires_at=datetime.now(timezone.utc) + timedelta(hours=48),
    )
    db_session.add(invitation)
    db_session.flush()

    assert invitation.email == "invitee@example.com"

    db_session.add(
        Invitation(
            email="other@example.com",
            role="employee",
            token_hash="invite-hash",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=48),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_invitation_allows_only_one_active_invitation_per_email(
    db_session: OrmSession,
) -> None:
    expires_at = datetime.now(timezone.utc) + timedelta(hours=48)
    db_session.add(
        Invitation(
            email="INVITEE@example.com",
            role="manager",
            token_hash="active-one",
            expires_at=expires_at,
        )
    )
    db_session.commit()

    # A second unconsumed, non-revoked invitation for the normalized email fails.
    db_session.add(
        Invitation(
            email="invitee@example.com",
            role="employee",
            token_hash="active-two",
            expires_at=expires_at,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # A used invitation does not prevent another invitation for this email.
    db_session.add(
        Invitation(
            email="invitee@example.com",
            role="employee",
            token_hash="used-invitation",
            expires_at=expires_at,
            used_at=datetime.now(timezone.utc),
        )
    )
    db_session.commit()

    # A revoked invitation also does not prevent another invitation.
    db_session.add(
        Invitation(
            email="invitee@example.com",
            role="employee",
            token_hash="revoked-invitation",
            expires_at=expires_at,
            revoked_at=datetime.now(timezone.utc),
        )
    )
    db_session.commit()


def test_active_invitation_index_is_partial_for_postgresql() -> None:
    index = next(
        index
        for index in Invitation.__table__.indexes
        if index.name == "uq_invitations_email_active"
    )
    sql = str(CreateIndex(index).compile(dialect=postgresql.dialect()))

    assert "UNIQUE INDEX uq_invitations_email_active" in sql
    assert "WHERE used_at IS NULL AND revoked_at IS NULL" in sql


def test_invitation_rejects_invalid_role(db_session: OrmSession) -> None:
    expires_at = datetime.now(timezone.utc) + timedelta(hours=48)
    db_session.add(
        Invitation(
            email="invalid-role@example.com",
            role="owner",
            token_hash="invalid-role-token",
            expires_at=expires_at,
        )
    )

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_manager_assignments_support_many_to_many_without_duplicates(
    db_session: OrmSession,
) -> None:
    manager_one = make_user(db_session, "manager-one@example.com", role="manager")
    manager_two = make_user(db_session, "manager-two@example.com", role="manager")
    employee_one = make_employee(db_session, "employee-one@example.com")
    employee_two = make_employee(db_session, "employee-two@example.com")

    first = ManagerAssignment(
        manager_user_id=manager_one.id,
        employee_id=employee_one.id,
    )
    db_session.add_all(
        [
            first,
            ManagerAssignment(
                manager_user_id=manager_one.id,
                employee_id=employee_two.id,
            ),
            ManagerAssignment(
                manager_user_id=manager_two.id,
                employee_id=employee_one.id,
            ),
        ]
    )
    db_session.flush()

    assert first.manager.id == manager_one.id
    assert first.employee.id == employee_one.id

    db_session.add(
        ManagerAssignment(
            manager_user_id=manager_one.id,
            employee_id=employee_one.id,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_manager_assignment_enforces_both_foreign_keys(db_session: OrmSession) -> None:
    employee = make_employee(db_session, "assigned@example.com")
    db_session.add(
        ManagerAssignment(manager_user_id=9876, employee_id=employee.id)
    )

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()

    manager = make_user(db_session, "manager@example.com", role="manager")
    db_session.add(
        ManagerAssignment(manager_user_id=manager.id, employee_id=9876)
    )

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_invitation_foreign_keys_require_existing_records(
    db_session: OrmSession,
) -> None:
    db_session.add(
        Invitation(
            email="invitee@example.com",
            role="employee",
            token_hash="invalid-employee-reference",
            employee_id=9876,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=48),
        )
    )

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()

    db_session.add(
        Invitation(
            email="invitee@example.com",
            role="employee",
            token_hash="invalid-creator-reference",
            created_by_user_id=9876,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=48),
        )
    )

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()
