import hashlib
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session as OrmSession, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base
from backend.app.models import User, UserSession
from backend.app.services.session_service import (
    SESSION_ABSOLUTE_LIFETIME,
    SESSION_IDLE_TIMEOUT,
    create_session,
    revoke_all_user_sessions,
    revoke_session,
    validate_session,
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
    test_session_factory = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
    )
    with test_session_factory() as session:
        yield session
    test_engine.dispose()


def make_user(db: OrmSession, *, is_active: bool = True) -> User:
    user = User(
        email="auth-test@example.com",
        password_hash="test-hash-not-a-real-password",
        role="employee",
        is_active=is_active,
    )
    db.add(user)
    db.flush()
    return user


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def get_session_by_token(db: OrmSession, token: str) -> UserSession:
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    session = db.scalar(
        select(UserSession).where(UserSession.token_hash == token_hash)
    )
    assert session is not None
    return session


def test_create_session_stores_only_hash_and_sets_expiry(
    db_session: OrmSession,
) -> None:
    user = make_user(db_session)
    now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)

    token = create_session(db_session, user, now=now)
    db_session.commit()
    stored_session = get_session_by_token(db_session, token)

    assert token not in stored_session.token_hash
    assert stored_session.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert as_utc(stored_session.created_at) == now
    assert as_utc(stored_session.last_seen_at) == now
    assert as_utc(stored_session.expires_at) == now + SESSION_ABSOLUTE_LIFETIME


def test_valid_session_is_accepted_and_activity_updates_idle_timestamp(
    db_session: OrmSession,
) -> None:
    user = make_user(db_session)
    created_at = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    token = create_session(db_session, user, now=created_at)
    db_session.commit()
    validation_time = created_at + timedelta(hours=1)

    validated = validate_session(db_session, token, now=validation_time)

    assert validated is not None
    assert validated.user_id == user.id
    db_session.commit()
    stored_session = get_session_by_token(db_session, token)
    assert as_utc(stored_session.last_seen_at) == validation_time


def test_validation_does_not_extend_absolute_expiry(db_session: OrmSession) -> None:
    user = make_user(db_session)
    created_at = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    token = create_session(db_session, user, now=created_at)
    db_session.commit()
    original_expiry = created_at + SESSION_ABSOLUTE_LIFETIME

    assert validate_session(
        db_session,
        token,
        now=created_at + timedelta(hours=1),
    ) is not None
    db_session.commit()

    stored_session = get_session_by_token(db_session, token)
    assert as_utc(stored_session.expires_at) == original_expiry


@pytest.mark.parametrize("token", [None, "", "unknown-token"])
def test_invalid_session_tokens_are_rejected(
    db_session: OrmSession,
    token: str | None,
) -> None:
    assert validate_session(db_session, token) is None


def test_revoked_session_is_rejected(db_session: OrmSession) -> None:
    user = make_user(db_session)
    now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    token = create_session(db_session, user, now=now)
    db_session.commit()

    assert revoke_session(db_session, token, now=now + timedelta(minutes=1))
    db_session.commit()
    assert validate_session(db_session, token, now=now + timedelta(minutes=2)) is None


def test_inactive_user_session_is_rejected(db_session: OrmSession) -> None:
    user = make_user(db_session)
    now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    token = create_session(db_session, user, now=now)
    db_session.commit()

    user.is_active = False
    db_session.commit()

    assert validate_session(db_session, token, now=now + timedelta(minutes=1)) is None


def test_absolute_expiry_is_enforced(db_session: OrmSession) -> None:
    user = make_user(db_session)
    created_at = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    token = create_session(db_session, user, now=created_at)
    db_session.commit()

    assert validate_session(
        db_session,
        token,
        now=created_at + SESSION_ABSOLUTE_LIFETIME,
    ) is None


def test_idle_expiry_is_enforced(db_session: OrmSession) -> None:
    user = make_user(db_session)
    created_at = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    token = create_session(db_session, user, now=created_at)
    db_session.commit()

    assert validate_session(
        db_session,
        token,
        now=created_at + SESSION_IDLE_TIMEOUT,
    ) is None


def test_individual_revocation_is_idempotent(db_session: OrmSession) -> None:
    user = make_user(db_session)
    now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    token = create_session(db_session, user, now=now)
    db_session.commit()

    assert revoke_session(db_session, token, now=now + timedelta(minutes=1))
    db_session.commit()
    assert not revoke_session(db_session, token, now=now + timedelta(minutes=2))
    db_session.commit()
    assert validate_session(db_session, token, now=now + timedelta(minutes=3)) is None


def test_revoking_all_user_sessions_is_scoped_and_idempotent(
    db_session: OrmSession,
) -> None:
    user = make_user(db_session)
    other_user = User(
        email="other@example.com",
        password_hash="test-hash-not-a-real-password",
        role="employee",
    )
    db_session.add(other_user)
    db_session.flush()

    now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    first_token = create_session(db_session, user, now=now)
    second_token = create_session(db_session, user, now=now + timedelta(seconds=1))
    other_token = create_session(db_session, other_user, now=now)
    db_session.commit()

    assert revoke_all_user_sessions(
        db_session,
        user.id,
        now=now + timedelta(minutes=1),
    ) == 2
    db_session.commit()
    assert revoke_all_user_sessions(
        db_session,
        user.id,
        now=now + timedelta(minutes=2),
    ) == 0
    db_session.commit()
    validation_time = now + timedelta(minutes=3)
    assert validate_session(db_session, first_token, now=validation_time) is None
    assert validate_session(db_session, second_token, now=validation_time) is None
    assert validate_session(db_session, other_token, now=validation_time) is not None
    db_session.commit()


def test_session_service_leaves_commit_ownership_to_caller(
    db_session: OrmSession,
) -> None:
    user = make_user(db_session)
    db_session.commit()
    commits: list[None] = []

    def record_commit(session: OrmSession) -> None:
        commits.append(None)

    event.listen(db_session, "before_commit", record_commit)

    now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    token = create_session(db_session, user, now=now)
    assert commits == []
    db_session.commit()
    assert len(commits) == 1
    commits.clear()

    assert validate_session(db_session, token, now=now + timedelta(minutes=1))
    assert commits == []
    db_session.commit()
    assert len(commits) == 1
    commits.clear()

    assert revoke_session(db_session, token, now=now + timedelta(minutes=2))
    assert commits == []
    db_session.commit()
    assert len(commits) == 1
    commits.clear()

    create_session(
        db_session,
        user,
        now=now + timedelta(minutes=3),
    )
    db_session.commit()
    commits.clear()
    assert revoke_all_user_sessions(
        db_session,
        user.id,
        now=now + timedelta(minutes=4),
    ) == 1
    assert commits == []
    db_session.commit()
    assert len(commits) == 1

    event.remove(db_session, "before_commit", record_commit)
