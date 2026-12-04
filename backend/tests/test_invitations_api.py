import hashlib
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.dependencies.auth import SESSION_COOKIE_NAME
from backend.app.main import app
from backend.app.models import Employee, Invitation, User
from backend.app.services.invitation_service import (
    activate_invitation,
    create_invitation,
)
from backend.app.services.password_service import verify_password
from backend.app.services.session_service import create_session

TRUSTED_ORIGIN = "http://localhost:5173"


@pytest.fixture
def invitation_context() -> Iterator[tuple[TestClient, sessionmaker[Session]]]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    test_session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    previous_overrides = app.dependency_overrides.copy()

    def override_get_db() -> Iterator[Session]:
        db = test_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, test_session_factory
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        engine.dispose()


def create_authenticated_user(
    session_factory: sessionmaker[Session], role: str = "admin"
) -> tuple[int, str]:
    with session_factory() as db:
        user = User(
            email=f"{role}@example.test",
            password_hash="unused-test-hash",
            role=role,
            is_active=True,
        )
        db.add(user)
        db.flush()
        token = create_session(db, user)
        db.commit()
        return user.id, token


def add_employee(
    session_factory: sessionmaker[Session],
    *,
    email: str = "invitee@example.test",
    is_active: bool = True,
) -> int:
    with session_factory() as db:
        employee = Employee(
            name="Demo Employee",
            email=email,
            department="Engineering",
            role="Developer",
            is_active=is_active,
        )
        db.add(employee)
        db.commit()
        return employee.id


def seed_invitation(
    session_factory: sessionmaker[Session],
    *,
    token: str,
    email: str = "invitee@example.test",
    employee_id: int | None = None,
    expires_at: datetime | None = None,
    used: bool = False,
    revoked: bool = False,
) -> int:
    now = datetime.now(timezone.utc)
    with session_factory() as db:
        invitation = Invitation(
            email=email,
            role="employee",
            employee_id=employee_id,
            token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
            created_at=now,
            expires_at=expires_at or now + timedelta(hours=48),
            used_at=now if used else None,
            revoked_at=now if revoked else None,
        )
        db.add(invitation)
        db.commit()
        return invitation.id


def user_for_email(session_factory: sessionmaker[Session], email: str) -> User | None:
    with session_factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is not None:
            db.expunge(user)
        return user


def test_admin_can_create_list_and_revoke_invitation(
    invitation_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = invitation_context
    admin_id, session_token = create_authenticated_user(session_factory)
    headers = {"Origin": TRUSTED_ORIGIN}
    cookies = {SESSION_COOKIE_NAME: session_token}

    created = client.post(
        "/invitations",
        headers=headers,
        cookies=cookies,
        json={"email": "  New.Employee@Example.Test ", "role": "employee"},
    )

    assert created.status_code == 201
    payload = created.json()
    assert payload["email"] == "new.employee@example.test"
    assert payload["role"] == "employee"
    assert payload["token"]
    assert "token_hash" not in payload
    token = payload["token"]
    with session_factory() as db:
        invitation = db.get(Invitation, payload["id"])
        assert invitation is not None
        assert invitation.created_by_user_id == admin_id
        assert invitation.token_hash != token
        assert invitation.token_hash == hashlib.sha256(token.encode()).hexdigest()

    listed = client.get("/invitations", cookies=cookies)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [payload["id"]]
    assert "token" not in listed.text
    assert "token_hash" not in listed.text

    revoked = client.post(
        f"/invitations/{payload['id']}/revoke",
        headers=headers,
        cookies=cookies,
    )
    assert revoked.status_code == 200
    assert revoked.json()["revoked_at"] is not None
    assert token not in revoked.text


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/invitations", {"email": "new@example.test"}),
        ("get", "/invitations", None),
        ("post", "/invitations/1/revoke", None),
    ],
)
def test_invitation_admin_endpoints_reject_non_admins(
    invitation_context: tuple[TestClient, sessionmaker[Session]],
    method: str,
    path: str,
    body: dict[str, str] | None,
) -> None:
    client, session_factory = invitation_context
    _, token = create_authenticated_user(session_factory, role="manager")
    request_kwargs = {
        "headers": {"Origin": TRUSTED_ORIGIN},
        "cookies": {SESSION_COOKIE_NAME: token},
    }
    if body is not None:
        request_kwargs["json"] = body
    response = getattr(client, method)(path, **request_kwargs)
    assert response.status_code == 403


def test_invitation_admin_endpoints_reject_missing_authentication(
    invitation_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = invitation_context
    response = client.post(
        "/invitations",
        headers={"Origin": TRUSTED_ORIGIN},
        json={"email": "new@example.test"},
    )
    assert response.status_code == 401


def test_create_invitation_rejects_admin_role_and_untrusted_origin(
    invitation_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = invitation_context
    _, token = create_authenticated_user(session_factory)
    cookies = {SESSION_COOKIE_NAME: token}

    forbidden_role = client.post(
        "/invitations",
        headers={"Origin": TRUSTED_ORIGIN},
        cookies=cookies,
        json={"email": "new@example.test", "role": "admin"},
    )
    assert forbidden_role.status_code == 422

    untrusted_origin = client.post(
        "/invitations",
        headers={"Origin": "https://attacker.example"},
        cookies=cookies,
        json={"email": "new@example.test"},
    )
    assert untrusted_origin.status_code == 403


def test_new_invitation_invalidates_previous_active_invitation(
    invitation_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = invitation_context
    _, token = create_authenticated_user(session_factory)
    headers = {"Origin": TRUSTED_ORIGIN}
    cookies = {SESSION_COOKIE_NAME: token}
    first = client.post(
        "/invitations",
        headers=headers,
        cookies=cookies,
        json={"email": "same@example.test"},
    )
    second = client.post(
        "/invitations",
        headers=headers,
        cookies=cookies,
        json={"email": " SAME@example.test "},
    )
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] != second.json()["id"]
    assert client.post(
        "/invitations/inspect", json={"token": first.json()["token"]}
    ).json() == {"valid": False}
    assert client.post(
        "/invitations/inspect", json={"token": second.json()["token"]}
    ).json() == {"valid": True}
    assert len(client.get("/invitations", cookies=cookies).json()) == 1


@pytest.mark.parametrize(
    ("token", "expires_in", "used", "revoked", "expected"),
    [
        ("expired-token", -timedelta(seconds=1), False, False, False),
        ("revoked-token", None, False, True, False),
        ("used-token", None, True, False, False),
        ("valid-token", None, False, False, True),
    ],
)
def test_public_inspection_reports_invitation_validity(
    invitation_context: tuple[TestClient, sessionmaker[Session]],
    token: str,
    expires_in: timedelta | None,
    used: bool,
    revoked: bool,
    expected: bool,
) -> None:
    client, session_factory = invitation_context
    expiry = (
        datetime.now(timezone.utc) + expires_in
        if expires_in is not None
        else None
    )
    seed_invitation(
        session_factory,
        token=token,
        expires_at=expiry,
        used=used,
        revoked=revoked,
    )
    response = client.post("/invitations/inspect", json={"token": token})
    assert response.status_code == 200
    assert response.json() == {"valid": expected}


@pytest.mark.parametrize(
    ("token", "expires_in", "used", "revoked"),
    [
        ("unknown-token", None, False, False),
        ("expired-token", -timedelta(seconds=1), False, False),
        ("revoked-token", None, False, True),
        ("used-token", None, True, False),
    ],
)
def test_activation_rejects_invalid_expired_revoked_or_used_tokens(
    invitation_context: tuple[TestClient, sessionmaker[Session]],
    token: str,
    expires_in: timedelta | None,
    used: bool,
    revoked: bool,
) -> None:
    client, session_factory = invitation_context
    expiry = datetime.now(timezone.utc) + expires_in if expires_in else None
    if token != "unknown-token":
        seed_invitation(
            session_factory,
            token=token,
            expires_at=expiry,
            used=used,
            revoked=revoked,
        )

    response = client.post(
        "/invitations/activate",
        headers={"Origin": TRUSTED_ORIGIN},
        json={"token": token, "password": "a-long-valid-password"},
    )
    assert response.status_code == 400
    assert response.json() == {
        "detail": "This invitation is invalid or no longer available."
    }
    assert "token" not in response.text


def test_activation_creates_user_and_consumes_linked_employee_invitation(
    invitation_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = invitation_context
    employee_id = add_employee(session_factory)
    _, admin_token = create_authenticated_user(session_factory)
    created = client.post(
        "/invitations",
        headers={"Origin": TRUSTED_ORIGIN},
        cookies={SESSION_COOKIE_NAME: admin_token},
        json={
            "email": " INVITEE@Example.Test ",
            "role": "employee",
            "employee_id": employee_id,
        },
    )
    invitation_token = created.json()["token"]

    response = client.post(
        "/invitations/activate",
        headers={"Origin": TRUSTED_ORIGIN},
        json={"token": invitation_token, "password": "a-long-valid-password"},
    )

    assert response.status_code == 200
    assert response.json() == {"message": "Account activated. You can now sign in."}
    assert invitation_token not in response.text
    user = user_for_email(session_factory, "invitee@example.test")
    assert user is not None
    assert user.employee_id == employee_id
    assert user.role == "employee"
    assert verify_password("a-long-valid-password", user.password_hash)
    assert client.post(
        "/invitations/inspect", json={"token": invitation_token}
    ).json() == {"valid": False}


@pytest.mark.parametrize("failure", ["email_mismatch", "inactive", "already_linked"])
def test_activation_rejects_ineligible_linked_employee(
    invitation_context: tuple[TestClient, sessionmaker[Session]],
    failure: str,
) -> None:
    client, session_factory = invitation_context
    employee_id = add_employee(session_factory)
    _, admin_token = create_authenticated_user(session_factory)
    created = client.post(
        "/invitations",
        headers={"Origin": TRUSTED_ORIGIN},
        cookies={SESSION_COOKIE_NAME: admin_token},
        json={"email": "invitee@example.test", "employee_id": employee_id},
    )
    assert created.status_code == 201
    invitation_token = created.json()["token"]

    with session_factory() as db:
        employee = db.get(Employee, employee_id)
        assert employee is not None
        if failure == "email_mismatch":
            employee.email = "changed@example.test"
        elif failure == "inactive":
            employee.is_active = False
        else:
            db.add(
                User(
                    email="invitee@example.test",
                    password_hash="existing-test-hash",
                    role="employee",
                    employee_id=employee_id,
                    is_active=True,
                )
            )
        db.commit()

    response = client.post(
        "/invitations/activate",
        headers={"Origin": TRUSTED_ORIGIN},
        json={"token": invitation_token, "password": "a-long-valid-password"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == (
        "This invitation is invalid or no longer available."
    )
    if failure != "already_linked":
        assert user_for_email(session_factory, "invitee@example.test") is None


def test_duplicate_account_and_repeated_activation_are_rejected(
    invitation_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = invitation_context
    _, admin_token = create_authenticated_user(session_factory)
    created = client.post(
        "/invitations",
        headers={"Origin": TRUSTED_ORIGIN},
        cookies={SESSION_COOKIE_NAME: admin_token},
        json={"email": "duplicate@example.test"},
    )
    invitation_token = created.json()["token"]
    activation = {
        "token": invitation_token,
        "password": "a-long-valid-password",
    }
    first = client.post(
        "/invitations/activate",
        headers={"Origin": TRUSTED_ORIGIN},
        json=activation,
    )
    repeated = client.post(
        "/invitations/activate",
        headers={"Origin": TRUSTED_ORIGIN},
        json=activation,
    )
    duplicate_invitation = client.post(
        "/invitations",
        headers={"Origin": TRUSTED_ORIGIN},
        cookies={SESSION_COOKIE_NAME: admin_token},
        json={"email": "duplicate@example.test"},
    )
    assert first.status_code == 200
    assert repeated.status_code == 400
    assert duplicate_invitation.status_code == 409
    assert user_for_email(session_factory, "duplicate@example.test") is not None


def test_activation_failure_rolls_back_user_and_invitation_changes(
    invitation_context: tuple[TestClient, sessionmaker[Session]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, session_factory = invitation_context
    token = "rollback-test-token"
    invitation_id = seed_invitation(session_factory, token=token)

    with session_factory() as db:
        def fail_commit() -> None:
            raise RuntimeError("simulated commit failure")

        monkeypatch.setattr(db, "commit", fail_commit)
        with pytest.raises(RuntimeError, match="simulated commit failure"):
            activate_invitation(db, token, "a-long-valid-password")

    with session_factory() as verification_db:
        invitation = verification_db.get(Invitation, invitation_id)
        assert invitation is not None
        assert invitation.used_at is None
        assert verification_db.scalar(
            select(User.id).where(User.email == "invitee@example.test")
        ) is None


def test_activation_failure_does_not_log_password_or_token(
    invitation_context: tuple[TestClient, sessionmaker[Session]],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, _ = invitation_context
    raw_token = "private-invitation-token"
    password = "private-password-value"
    password_hash = "private-password-hash-value"

    def fail_activation(db, token: str, submitted_password: str) -> None:
        raise RuntimeError(
            f"diagnostic data: {token} {submitted_password} {password_hash}"
        )

    monkeypatch.setattr(
        "backend.app.routes.invitations.activate_invitation",
        fail_activation,
    )
    response = client.post(
        "/invitations/activate",
        headers={"Origin": TRUSTED_ORIGIN},
        json={"token": raw_token, "password": password},
    )

    assert response.status_code == 500
    assert raw_token not in caplog.text
    assert password not in caplog.text
    assert password_hash not in caplog.text
