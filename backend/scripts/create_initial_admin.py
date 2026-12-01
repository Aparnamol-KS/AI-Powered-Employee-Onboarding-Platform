"""Interactively provision the first OnboardIQ administrator."""

from __future__ import annotations

import getpass
import re
import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app import database
from backend.app.models import User
from backend.app.services.password_service import hash_password

# A fixed, project-specific PostgreSQL transaction advisory lock key.
# Decimal form: 5714577885345498161. Keep this value stable for all bootstrap
# processes; the matching protocol is documented in docs/operations/first-admin.md.
INITIAL_ADMIN_ADVISORY_LOCK_ID = 0x4F4E424F41524431
MINIMUM_PASSWORD_LENGTH = 12
_EMAIL_LOCAL_PART = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+$")
_EMAIL_DOMAIN_LABEL = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?$")


class ProvisioningError(Exception):
    """Safe error message for an unsuccessful initial-admin operation."""


class AdministratorAlreadyExistsError(ProvisioningError):
    """Raised when any administrator account already exists."""


def normalize_and_validate_email(email: str) -> str:
    normalized = email.strip().lower()
    if len(normalized) > 320 or normalized.count("@") != 1:
        raise ProvisioningError("Enter a valid email address.")

    local_part, domain = normalized.split("@")
    if (
        not local_part
        or len(local_part) > 64
        or local_part.startswith(".")
        or local_part.endswith(".")
        or ".." in local_part
        or not _EMAIL_LOCAL_PART.fullmatch(local_part)
    ):
        raise ProvisioningError("Enter a valid email address.")

    labels = domain.split(".")
    if (
        len(labels) < 2
        or any(not _EMAIL_DOMAIN_LABEL.fullmatch(label) for label in labels)
        or len(domain) > 253
    ):
        raise ProvisioningError("Enter a valid email address.")

    return normalized


def validate_password(password: str, confirmation: str) -> None:
    if not password:
        raise ProvisioningError("Password must not be empty.")
    if len(password) < MINIMUM_PASSWORD_LENGTH:
        raise ProvisioningError(
            f"Password must be at least {MINIMUM_PASSWORD_LENGTH} characters long."
        )
    if password != confirmation:
        raise ProvisioningError("Password confirmation does not match.")


def acquire_initial_admin_lock(db: Session) -> None:
    """Acquire the shared bootstrap lock for the current PostgreSQL transaction."""
    if db.get_bind().dialect.name != "postgresql":
        raise ProvisioningError(
            "Initial administrator provisioning requires PostgreSQL."
        )

    db.execute(
        select(func.pg_advisory_xact_lock(INITIAL_ADMIN_ADVISORY_LOCK_ID))
    )


def create_initial_admin(db: Session, email: str, password: str) -> int:
    """Create the first admin atomically; the CLI caller owns this transaction."""
    normalized_email = normalize_and_validate_email(email)
    validate_password(password, password)

    try:
        db.begin()
        acquire_initial_admin_lock(db)

        existing_admin_id = db.scalar(
            select(User.id).where(User.role == "admin").limit(1)
        )
        if existing_admin_id is not None:
            raise AdministratorAlreadyExistsError(
                "An administrator already exists; initial provisioning is disabled."
            )

        administrator = User(
            email=normalized_email,
            password_hash=hash_password(password),
            role="admin",
            employee_id=None,
            is_active=True,
        )
        db.add(administrator)
        db.flush()
        administrator_id = administrator.id
        db.commit()
        return administrator_id
    except AdministratorAlreadyExistsError:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise ProvisioningError(
            "Initial administrator provisioning failed; changes were rolled back."
        ) from exc


def _has_interactive_terminal() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def main(argv: list[str] | None = None) -> int:
    """Prompt for credentials and create the first admin without CLI secrets."""
    arguments = sys.argv[1:] if argv is None else argv
    if arguments:
        print("This command does not accept command-line arguments.", file=sys.stderr)
        return 2

    if not _has_interactive_terminal():
        print("Run this command from an interactive terminal.", file=sys.stderr)
        return 2

    if database.engine is None:
        print("DATABASE_URL is not configured.", file=sys.stderr)
        return 1

    try:
        email = input("Administrator email: ")
        normalized_email = normalize_and_validate_email(email)
        password = getpass.getpass("Password (input hidden): ")
        confirmation = getpass.getpass("Confirm password: ")
        validate_password(password, confirmation)
    except (EOFError, KeyboardInterrupt):
        print("Provisioning cancelled.", file=sys.stderr)
        return 1
    except ProvisioningError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    try:
        db = database.SessionLocal()
    except Exception:
        print(
            "Could not open a database session; check the database configuration.",
            file=sys.stderr,
        )
        return 1

    try:
        create_initial_admin(db, normalized_email, password)
    except ProvisioningError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        db.close()

    print("Initial administrator created successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
