import hashlib
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session as OrmSession, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.dependencies.auth import (
    AUTHENTICATION_ERROR,
    SESSION_COOKIE_NAME,
    require_admin,
)
from backend.app.main import app
from backend.app.models import Employee, User, UserSession
from backend.app.services.password_service import hash_password
from backend.app.services.session_service import (
    SESSION_ABSOLUTE_LIFETIME,
    create_session,
    revoke_session,
)


@pytest.fixture
def auth_test_context() -> Iterator[tuple[TestClient, sessionmaker[OrmSession]]]:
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
    test_session_factory = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
    )
    previous_overrides = app.dependency_overrides.copy()

    def override_get_db() -> Iterator[OrmSession]:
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
        test_engine.dispose()


@pytest.fixture
def admin_authorization_context(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
) -> Iterator[tuple[TestClient, sessionmaker[OrmSession]]]:
    _, session_factory = auth_test_context
    test_app = FastAPI()

    @test_app.get("/admin-check")
    def admin_check(current_user: User = Depends(require_admin)) -> dict[str, int]:
        return {"user_id": current_user.id}

    def override_get_db() -> Iterator[OrmSession]:
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    test_app.dependency_overrides[get_db] = override_get_db
    with TestClient(test_app) as client:
        yield client, session_factory


def create_user_and_session(
    session_factory: sessionmaker[OrmSession],
    *,
    now: datetime | None = None,
    is_active: bool = True,
    role: str = "employee",
) -> tuple[int, str]:
    with session_factory() as db:
        employee = Employee(
            name="Test Employee",
            email="api-employee@example.com",
            department="Engineering",
            role="Developer",
        )
        db.add(employee)
        db.flush()
        user = User(
            email="api-user@example.com",
            password_hash="test-password-hash",
            role=role,
            employee_id=employee.id,
            is_active=is_active,
        )
        db.add(user)
        db.flush()
        token = create_session(db, user, now=now)
        db.commit()
        return user.id, token


def get_session_record(
    session_factory: sessionmaker[OrmSession],
    token: str,
) -> UserSession:
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    with session_factory() as db:
        session = db.scalar(
            select(UserSession).where(UserSession.token_hash == token_hash)
        )
        assert session is not None
        db.expunge(session)
        return session


def create_user(
    session_factory: sessionmaker[OrmSession],
    *,
    email: str = "login@example.com",
    password: str = "correct-password",
    is_active: bool = True,
) -> int:
    with session_factory() as db:
        user = User(
            email=email,
            password_hash=hash_password(password),
            role="employee",
            is_active=is_active,
        )
        db.add(user)
        db.commit()
        return user.id


def configure_auth_environment(
    monkeypatch: pytest.MonkeyPatch,
    *,
    origin: str,
    environment: str = "production",
    secure_cookie: str | None = None,
) -> None:
    monkeypatch.setenv("ONBOARDIQ_ENV", environment)
    monkeypatch.setenv("TRUSTED_FRONTEND_ORIGINS", origin)
    if secure_cookie is None:
        monkeypatch.delenv("SESSION_COOKIE_SECURE", raising=False)
    else:
        monkeypatch.setenv("SESSION_COOKIE_SECURE", secure_cookie)


def read_set_cookie(response, cookie_name: str = SESSION_COOKIE_NAME):
    cookie = SimpleCookie()
    cookie.load(response.headers["set-cookie"])
    assert cookie_name in cookie
    return cookie[cookie_name]


def count_sessions(session_factory: sessionmaker[OrmSession]) -> int:
    with session_factory() as db:
        return len(db.scalars(select(UserSession)).all())


def test_missing_cookie_returns_401(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
) -> None:
    client, _ = auth_test_context

    response = client.get("/auth/me")

    assert response.status_code == 401
    assert response.json() == {"detail": "Authentication required."}


def test_session_token_in_query_is_not_accepted(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
) -> None:
    client, _ = auth_test_context

    response = client.get("/auth/me", params={"session_token": "not-a-cookie"})

    assert response.status_code == 401


def test_invalid_cookie_returns_401(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
) -> None:
    client, _ = auth_test_context

    response = client.get(
        "/auth/me",
        cookies={SESSION_COOKIE_NAME: "invalid-token"},
    )

    assert response.status_code == 401


def test_valid_session_returns_safe_current_user_response(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
) -> None:
    client, session_factory = auth_test_context
    user_id, token = create_user_and_session(session_factory)
    request_started = datetime.now(timezone.utc)

    response = client.get(
        "/auth/me",
        cookies={SESSION_COOKIE_NAME: token},
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": user_id,
        "email": "api-user@example.com",
        "role": "employee",
        "employee_id": 1,
    }
    assert "password_hash" not in response.json()
    assert "token" not in response.json()

    session = get_session_record(session_factory, token)
    last_seen_at = session.last_seen_at
    if last_seen_at.tzinfo is None:
        last_seen_at = last_seen_at.replace(tzinfo=timezone.utc)
    assert last_seen_at >= request_started


def test_revoked_session_returns_401(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
) -> None:
    client, session_factory = auth_test_context
    _, token = create_user_and_session(session_factory)
    with session_factory() as db:
        assert revoke_session(db, token)
        db.commit()

    response = client.get("/auth/me", cookies={SESSION_COOKIE_NAME: token})

    assert response.status_code == 401


def test_expired_session_returns_401(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
) -> None:
    client, session_factory = auth_test_context
    created_at = datetime.now(timezone.utc) - SESSION_ABSOLUTE_LIFETIME - timedelta(
        seconds=1
    )
    _, token = create_user_and_session(session_factory, now=created_at)

    response = client.get("/auth/me", cookies={SESSION_COOKIE_NAME: token})

    assert response.status_code == 401


def test_idle_expired_session_returns_401(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
) -> None:
    client, session_factory = auth_test_context
    now = datetime.now(timezone.utc)
    _, token = create_user_and_session(
        session_factory,
        now=now - timedelta(days=2),
    )
    with session_factory() as db:
        session = db.scalar(
            select(UserSession).where(
                UserSession.token_hash == hashlib.sha256(token.encode()).hexdigest()
            )
        )
        assert session is not None
        session.last_seen_at = now - timedelta(hours=25)
        db.commit()

    response = client.get("/auth/me", cookies={SESSION_COOKIE_NAME: token})

    assert response.status_code == 401


def test_inactive_user_session_returns_401(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
) -> None:
    client, session_factory = auth_test_context
    _, token = create_user_and_session(session_factory, is_active=False)

    response = client.get("/auth/me", cookies={SESSION_COOKIE_NAME: token})

    assert response.status_code == 401


def test_health_remains_public(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
) -> None:
    client, _ = auth_test_context

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_admin_authorization_returns_authenticated_admin(
    admin_authorization_context: tuple[TestClient, sessionmaker[OrmSession]],
) -> None:
    client, session_factory = admin_authorization_context
    admin_id, token = create_user_and_session(session_factory, role="admin")

    response = client.get(
        "/admin-check",
        cookies={SESSION_COOKIE_NAME: token},
    )

    assert response.status_code == 200
    assert response.json() == {"user_id": admin_id}


@pytest.mark.parametrize("role", ["employee", "manager"])
def test_non_admin_authenticated_user_is_forbidden(
    admin_authorization_context: tuple[TestClient, sessionmaker[OrmSession]],
    role: str,
) -> None:
    client, session_factory = admin_authorization_context
    _, token = create_user_and_session(session_factory, role=role)

    response = client.get(
        "/admin-check",
        cookies={SESSION_COOKIE_NAME: token},
    )

    assert response.status_code == 403
    assert response.json() == {"detail": "Administrator access required."}


@pytest.mark.parametrize("cookie", [None, "invalid-session-token"])
def test_admin_authorization_preserves_unauthenticated_401(
    admin_authorization_context: tuple[TestClient, sessionmaker[OrmSession]],
    cookie: str | None,
) -> None:
    client, _ = admin_authorization_context
    cookies = {SESSION_COOKIE_NAME: cookie} if cookie is not None else None

    response = client.get("/admin-check", cookies=cookies)

    assert response.status_code == 401
    assert response.json() == {"detail": AUTHENTICATION_ERROR}


@pytest.mark.parametrize(
    ("environment", "secure_cookie", "secure_expected", "origin"),
    [
        ("production", None, True, "https://ui.example.test"),
        ("development", "false", False, "http://localhost:5173"),
    ],
)
def test_login_sets_cookie_and_creates_session(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
    monkeypatch: pytest.MonkeyPatch,
    environment: str,
    secure_cookie: str | None,
    secure_expected: bool,
    origin: str,
) -> None:
    client, session_factory = auth_test_context
    configure_auth_environment(
        monkeypatch,
        origin=origin,
        environment=environment,
        secure_cookie=secure_cookie,
    )
    user_id = create_user(session_factory)

    response = client.post(
        "/auth/login",
        headers={"Origin": origin},
        json={"email": "  LOGIN@Example.COM ", "password": "correct-password"},
    )

    assert response.status_code == 200
    assert response.json() == {"message": "Login successful."}
    cookie = read_set_cookie(response)
    token = cookie.value
    cookie_header = response.headers["set-cookie"].lower()
    assert "httponly" in cookie_header
    assert "samesite=lax" in cookie_header
    assert "path=/" in cookie_header
    assert "max-age=604800" in cookie_header
    assert ("secure" in cookie_header) is secure_expected
    assert token not in response.text

    stored_session = get_session_record(session_factory, token)
    assert token != stored_session.token_hash
    assert stored_session.user_id == user_id

    # A successful login produced a session that the existing dependency accepts.
    current_user = client.get(
        "/auth/me",
        cookies={SESSION_COOKIE_NAME: token},
    )
    assert current_user.status_code == 200
    assert current_user.json()["id"] == user_id


@pytest.mark.parametrize(
    ("email", "password", "active", "create_account"),
    [
        ("missing@example.com", "correct-password", True, False),
        ("login@example.com", "wrong-password", True, True),
        ("login@example.com", "correct-password", False, True),
    ],
    ids=["unknown-email", "incorrect-password", "inactive-account"],
)
def test_failed_login_returns_same_401_and_creates_no_session(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
    monkeypatch: pytest.MonkeyPatch,
    email: str,
    password: str,
    active: bool,
    create_account: bool,
) -> None:
    client, session_factory = auth_test_context
    origin = "https://ui.example.test"
    configure_auth_environment(monkeypatch, origin=origin)
    if create_account:
        create_user(session_factory, is_active=active)

    response = client.post(
        "/auth/login",
        headers={"Origin": origin},
        json={"email": email, "password": password},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": AUTHENTICATION_ERROR}
    assert count_sessions(session_factory) == 0
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize("origin", [None, "https://attacker.example"])
def test_login_rejects_missing_or_untrusted_origin(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
    monkeypatch: pytest.MonkeyPatch,
    origin: str | None,
) -> None:
    client, session_factory = auth_test_context
    trusted_origin = "https://ui.example.test"
    configure_auth_environment(monkeypatch, origin=trusted_origin)
    create_user(session_factory)
    headers = {"Origin": origin} if origin is not None else {}

    response = client.post(
        "/auth/login",
        headers=headers,
        json={"email": "login@example.com", "password": "correct-password"},
    )

    assert response.status_code == 403
    assert count_sessions(session_factory) == 0


def test_logout_revokes_session_and_clears_cookie(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_factory = auth_test_context
    origin = "https://ui.example.test"
    configure_auth_environment(monkeypatch, origin=origin)
    _, token = create_user_and_session(session_factory)

    response = client.post(
        "/auth/logout",
        headers={"Origin": origin},
        cookies={SESSION_COOKIE_NAME: token},
    )

    assert response.status_code == 200
    assert response.json() == {"message": "Logout successful."}
    assert token not in response.text
    cleared_cookie = response.headers["set-cookie"].lower()
    assert f"{SESSION_COOKIE_NAME}=" in cleared_cookie
    assert "max-age=0" in cleared_cookie
    assert "path=/" in cleared_cookie
    assert "httponly" in cleared_cookie
    assert "secure" in cleared_cookie
    assert "samesite=lax" in cleared_cookie
    assert get_session_record(session_factory, token).revoked_at is not None


@pytest.mark.parametrize("cookie_value", [None, "invalid-token", "revoked-token"])
def test_logout_is_successful_without_a_valid_session_cookie(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
    monkeypatch: pytest.MonkeyPatch,
    cookie_value: str | None,
) -> None:
    client, session_factory = auth_test_context
    origin = "https://ui.example.test"
    configure_auth_environment(monkeypatch, origin=origin)
    cookies = None
    if cookie_value == "revoked-token":
        _, cookie_value = create_user_and_session(session_factory)
        with session_factory() as db:
            assert revoke_session(db, cookie_value)
            db.commit()
    if cookie_value is not None:
        cookies = {SESSION_COOKIE_NAME: cookie_value}

    response = client.post(
        "/auth/logout",
        headers={"Origin": origin},
        cookies=cookies,
    )

    assert response.status_code == 200
    assert response.json() == {"message": "Logout successful."}
    assert "token" not in response.json()
    assert "max-age=0" in response.headers["set-cookie"].lower()


@pytest.mark.parametrize("origin", [None, "https://attacker.example"])
def test_logout_rejects_missing_or_untrusted_origin(
    auth_test_context: tuple[TestClient, sessionmaker[OrmSession]],
    monkeypatch: pytest.MonkeyPatch,
    origin: str | None,
) -> None:
    client, session_factory = auth_test_context
    trusted_origin = "https://ui.example.test"
    configure_auth_environment(monkeypatch, origin=trusted_origin)
    _, token = create_user_and_session(session_factory)
    headers = {"Origin": origin} if origin is not None else {}

    response = client.post(
        "/auth/logout",
        headers=headers,
        cookies={SESSION_COOKIE_NAME: token},
    )

    assert response.status_code == 403
    assert get_session_record(session_factory, token).revoked_at is None
