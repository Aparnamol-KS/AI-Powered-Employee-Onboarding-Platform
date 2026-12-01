from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session as OrmSession, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app import database
from backend.app.database import Base
from backend.app.models import User
from backend.app.services.password_service import verify_password
from backend.scripts import create_initial_admin as provisioning


@pytest.fixture
def test_session_factory() -> Iterator[sessionmaker[OrmSession]]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    try:
        yield factory
    finally:
        engine.dispose()


def create_admin(factory: sessionmaker[OrmSession], *, active: bool) -> None:
    with factory() as db:
        db.add(
            User(
                email="existing-admin@example.test",
                password_hash="unused-test-hash",
                role="admin",
                is_active=active,
            )
        )
        db.commit()


def use_sqlite_lock_for_unit_test(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(provisioning, "acquire_initial_admin_lock", lambda db: None)


def test_create_initial_admin_normalizes_email_and_hashes_password(
    test_session_factory: sessionmaker[OrmSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_sqlite_lock_for_unit_test(monkeypatch)
    password = "long-enough-password"

    with test_session_factory() as db:
        admin_id = provisioning.create_initial_admin(
            db, "  FIRST.ADMIN@Example.TEST ", password
        )

    with test_session_factory() as db:
        administrator = db.get(User, admin_id)

    assert administrator is not None
    assert administrator.email == "first.admin@example.test"
    assert administrator.role == "admin"
    assert administrator.employee_id is None
    assert administrator.is_active is True
    assert administrator.password_hash != password
    assert verify_password(password, administrator.password_hash)


@pytest.mark.parametrize("active", [True, False], ids=["active", "inactive"])
def test_refuses_bootstrap_if_any_admin_exists(
    test_session_factory: sessionmaker[OrmSession],
    monkeypatch: pytest.MonkeyPatch,
    active: bool,
) -> None:
    use_sqlite_lock_for_unit_test(monkeypatch)
    create_admin(test_session_factory, active=active)

    with test_session_factory() as db:
        with pytest.raises(
            provisioning.AdministratorAlreadyExistsError,
            match="administrator already exists",
        ):
            provisioning.create_initial_admin(
                db, "another-admin@example.test", "long-enough-password"
            )

    with test_session_factory() as db:
        admins = db.scalars(select(User).where(User.role == "admin")).all()
    assert len(admins) == 1


@pytest.mark.parametrize(
    "email",
    ["", "no-at-sign", "two@@example.test", "local@", "local@invalid_domain.test"],
)
def test_rejects_invalid_email(email: str) -> None:
    with pytest.raises(provisioning.ProvisioningError, match="valid email"):
        provisioning.normalize_and_validate_email(email)


@pytest.mark.parametrize("password", ["", "short-pass"])
def test_rejects_empty_or_short_password(password: str) -> None:
    with pytest.raises(provisioning.ProvisioningError, match="Password"):
        provisioning.validate_password(password, password)


def test_rejects_password_confirmation_mismatch() -> None:
    with pytest.raises(provisioning.ProvisioningError, match="does not match"):
        provisioning.validate_password("long-enough-password", "different-password")


def test_refuses_noninteractive_execution(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(provisioning, "_has_interactive_terminal", lambda: False)

    result = provisioning.main([])

    assert result != 0
    assert "interactive terminal" in capsys.readouterr().err


def test_cli_prompts_and_prints_success_after_creation(
    test_session_factory: sessionmaker[OrmSession],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    use_sqlite_lock_for_unit_test(monkeypatch)
    factory = test_session_factory
    monkeypatch.setattr(database, "engine", factory.kw["bind"])
    monkeypatch.setattr(database, "SessionLocal", factory)
    monkeypatch.setattr(provisioning, "_has_interactive_terminal", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _prompt: "  Admin@Example.Test ")
    password_values = iter(["long-enough-password", "long-enough-password"])
    monkeypatch.setattr(
        provisioning.getpass,
        "getpass",
        lambda _prompt: next(password_values),
    )

    result = provisioning.main([])

    assert result == 0
    output = capsys.readouterr()
    assert "created successfully" in output.out
    assert "long-enough-password" not in output.out + output.err
    with factory() as db:
        administrator = db.scalar(
            select(User).where(User.email == "admin@example.test")
        )
    assert administrator is not None
    assert verify_password("long-enough-password", administrator.password_hash)


def test_refuses_command_line_arguments(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(provisioning, "_has_interactive_terminal", lambda: True)

    result = provisioning.main(["password-must-not-be-accepted"])

    assert result != 0
    assert "does not accept command-line arguments" in capsys.readouterr().err


def test_creation_failure_rolls_back(
    test_session_factory: sessionmaker[OrmSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_sqlite_lock_for_unit_test(monkeypatch)

    def fail_flush(
        dbapi_connection, cursor, statement, parameters, context, executemany
    ):
        if "INSERT INTO users" in statement:
            raise RuntimeError("simulated insert failure")

    with test_session_factory() as db:
        event.listen(db.get_bind(), "before_cursor_execute", fail_flush)
        with pytest.raises(
            provisioning.ProvisioningError,
            match="changes were rolled back",
        ):
            provisioning.create_initial_admin(
                db, "rollback@example.test", "long-enough-password"
            )
        event.remove(db.get_bind(), "before_cursor_execute", fail_flush)

    with test_session_factory() as db:
        assert db.scalar(
            select(User.id).where(User.email == "rollback@example.test")
        ) is None


def test_commit_failure_has_no_success_message(
    test_session_factory: sessionmaker[OrmSession],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    use_sqlite_lock_for_unit_test(monkeypatch)
    factory = test_session_factory
    test_engine = factory.kw["bind"]
    monkeypatch.setattr(database, "engine", test_engine)
    monkeypatch.setattr(database, "SessionLocal", factory)
    monkeypatch.setattr(provisioning, "_has_interactive_terminal", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _prompt: "cli-admin@example.test")
    password_values = iter(["long-enough-password", "long-enough-password"])
    monkeypatch.setattr(
        provisioning.getpass,
        "getpass",
        lambda _prompt: next(password_values),
    )

    with factory() as db:
        def fail_commit() -> None:
            raise RuntimeError("simulated commit failure")

        monkeypatch.setattr(db, "commit", fail_commit)
        monkeypatch.setattr(database, "SessionLocal", lambda: db)

        result = provisioning.main([])

    output = capsys.readouterr()
    assert result != 0
    assert "Initial administrator created successfully" not in output.out
    assert "changes were rolled back" in output.err

    with factory() as db:
        assert db.scalar(
            select(User.id).where(User.email == "cli-admin@example.test")
        ) is None


def test_advisory_lock_is_limited_to_postgresql(
    test_session_factory: sessionmaker[OrmSession],
) -> None:
    with test_session_factory() as db:
        with pytest.raises(
            provisioning.ProvisioningError,
            match="requires PostgreSQL",
        ):
            provisioning.acquire_initial_admin_lock(db)

