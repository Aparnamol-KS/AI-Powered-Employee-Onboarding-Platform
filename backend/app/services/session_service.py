from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.app.models import User, UserSession

SESSION_ABSOLUTE_LIFETIME = timedelta(days=7)
SESSION_IDLE_TIMEOUT = timedelta(hours=24)
SESSION_TOKEN_BYTES = 32


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    """Treat naive SQLite-returned timestamps as UTC for comparison."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(
    db: Session,
    user: User,
    *,
    now: datetime | None = None,
) -> str:
    """Stage a session and return its raw token; the caller owns the commit."""
    created_at = _as_utc(now or _utc_now())
    token = secrets.token_urlsafe(SESSION_TOKEN_BYTES)
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=_hash_token(token),
            created_at=created_at,
            last_seen_at=created_at,
            expires_at=created_at + SESSION_ABSOLUTE_LIFETIME,
        )
    )
    return token


def validate_session(
    db: Session,
    token: str | None,
    *,
    now: datetime | None = None,
) -> UserSession | None:
    """Return a valid session and refresh its idle timestamp, or None."""
    if not isinstance(token, str) or not token:
        return None

    current_time = _as_utc(now or _utc_now())
    session = db.scalar(
        select(UserSession).where(UserSession.token_hash == _hash_token(token))
    )
    if session is None or session.revoked_at is not None:
        return None

    if session.user is None or not session.user.is_active:
        return None

    if _as_utc(session.expires_at) <= current_time:
        return None

    if _as_utc(session.last_seen_at) <= current_time - SESSION_IDLE_TIMEOUT:
        return None

    session.last_seen_at = current_time
    return session


def revoke_session(
    db: Session,
    token: str | None,
    *,
    now: datetime | None = None,
) -> bool:
    """Revoke one token; return True only when an active record was changed."""
    if not isinstance(token, str) or not token:
        return False

    session = db.scalar(
        select(UserSession).where(UserSession.token_hash == _hash_token(token))
    )
    if session is None or session.revoked_at is not None:
        return False

    session.revoked_at = _as_utc(now or _utc_now())
    return True


def revoke_all_user_sessions(
    db: Session,
    user_id: int,
    *,
    now: datetime | None = None,
) -> int:
    """Revoke all currently unrevoked sessions and return the changed count."""
    revoked_at = _as_utc(now or _utc_now())
    result = db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=revoked_at)
    )
    return result.rowcount or 0
