from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.models import Employee, Invitation, User
from backend.app.services.password_service import hash_password

INVITATION_LIFETIME = timedelta(hours=48)
INVITATION_TOKEN_BYTES = 32
INVITABLE_ROLES = frozenset({"employee", "manager"})


class InvitationNotFoundError(Exception):
    """Raised when an administrator references an unknown invitation."""


class InvitationEmployeeNotFoundError(Exception):
    """Raised when an administrator references an unknown employee."""


class InvitationConflictError(Exception):
    """Raised when an invitation conflicts with an existing account or state."""


class InvalidInvitationError(Exception):
    """Raised when a public token cannot be used to activate an account."""


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _employee_is_eligible(db: Session, invitation: Invitation) -> bool:
    if invitation.employee_id is None:
        return True

    employee = db.get(Employee, invitation.employee_id)
    if (
        employee is None
        or not employee.is_active
        or _normalize_email(employee.email) != invitation.email
    ):
        return False

    linked_user_id = db.scalar(
        select(User.id).where(User.employee_id == employee.id).limit(1)
    )
    return linked_user_id is None


def _invitation_is_valid(
    db: Session,
    invitation: Invitation | None,
    now: datetime,
) -> bool:
    if (
        invitation is None
        or invitation.used_at is not None
        or invitation.revoked_at is not None
        or _as_utc(invitation.expires_at) <= now
        or invitation.role not in INVITABLE_ROLES
    ):
        return False

    existing_user_id = db.scalar(
        select(User.id).where(User.email == invitation.email).limit(1)
    )
    return existing_user_id is None and _employee_is_eligible(db, invitation)


def create_invitation(
    db: Session,
    *,
    email: str,
    role: str,
    created_by_user_id: int,
    employee_id: int | None = None,
) -> tuple[Invitation, str]:
    normalized_email = _normalize_email(email)
    now = _now_utc()

    try:
        if role not in INVITABLE_ROLES:
            raise InvitationConflictError("This role cannot be invited.")

        existing_user_id = db.scalar(
            select(User.id).where(User.email == normalized_email).limit(1)
        )
        if existing_user_id is not None:
            raise InvitationConflictError("An account already exists for this email.")

        if employee_id is not None:
            employee = db.get(Employee, employee_id)
            if employee is None:
                raise InvitationEmployeeNotFoundError
            if (
                not employee.is_active
                or _normalize_email(employee.email) != normalized_email
            ):
                raise InvitationConflictError(
                    "The employee record is not eligible for this invitation."
                )
            linked_user_id = db.scalar(
                select(User.id).where(User.employee_id == employee_id).limit(1)
            )
            if linked_user_id is not None:
                raise InvitationConflictError(
                    "The employee record is already linked to an account."
                )

        previous_invitations = db.scalars(
            select(Invitation).where(
                Invitation.email == normalized_email,
                Invitation.used_at.is_(None),
                Invitation.revoked_at.is_(None),
            )
        ).all()
        for previous in previous_invitations:
            previous.revoked_at = now
        if previous_invitations:
            db.flush()

        token = secrets.token_urlsafe(INVITATION_TOKEN_BYTES)
        invitation = Invitation(
            email=normalized_email,
            role=role,
            employee_id=employee_id,
            token_hash=_hash_token(token),
            created_by_user_id=created_by_user_id,
            created_at=now,
            expires_at=now + INVITATION_LIFETIME,
        )
        db.add(invitation)
        db.flush()
        db.commit()
        return invitation, token
    except InvitationConflictError:
        db.rollback()
        raise
    except InvitationEmployeeNotFoundError:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise InvitationConflictError(
            "An active invitation or account already exists."
        ) from exc
    except Exception:
        db.rollback()
        raise


def list_pending_invitations(db: Session) -> list[Invitation]:
    now = _now_utc()
    statement = (
        select(Invitation)
        .where(
            Invitation.used_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.expires_at > now,
        )
        .order_by(Invitation.created_at.desc(), Invitation.id.desc())
    )
    return list(db.scalars(statement).all())


def revoke_invitation(db: Session, invitation_id: int) -> Invitation:
    try:
        invitation = db.get(Invitation, invitation_id)
        if invitation is None:
            raise InvitationNotFoundError
        if invitation.used_at is not None:
            raise InvitationConflictError("A used invitation cannot be revoked.")

        if invitation.revoked_at is None:
            invitation.revoked_at = _now_utc()
            db.commit()
        return invitation
    except (InvitationNotFoundError, InvitationConflictError):
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


def inspect_invitation(db: Session, token: str) -> bool:
    if not isinstance(token, str) or not token:
        return False

    invitation = db.scalar(
        select(Invitation).where(Invitation.token_hash == _hash_token(token))
    )
    return _invitation_is_valid(db, invitation, _now_utc())


def activate_invitation(db: Session, token: str, password: str) -> User:
    now = _now_utc()
    try:
        if not isinstance(token, str) or not token:
            raise InvalidInvitationError

        invitation = db.scalar(
            select(Invitation)
            .where(Invitation.token_hash == _hash_token(token))
            .with_for_update()
        )
        if not _invitation_is_valid(db, invitation, now):
            raise InvalidInvitationError
        assert invitation is not None

        user = User(
            email=invitation.email,
            password_hash=hash_password(password),
            role=invitation.role,
            employee_id=invitation.employee_id,
            is_active=True,
        )
        invitation.used_at = now
        db.add(user)
        db.flush()
        db.commit()
        return user
    except InvalidInvitationError:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise InvalidInvitationError from exc
    except Exception:
        db.rollback()
        raise
