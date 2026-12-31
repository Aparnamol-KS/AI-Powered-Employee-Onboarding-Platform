from fastapi import Cookie, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.app.config import is_trusted_frontend_origin
from backend.app.database import get_db
from backend.app.models import Employee, User
from backend.app.services.session_service import validate_session

SESSION_COOKIE_NAME = "onboardiq_session"
AUTHENTICATION_ERROR = "Authentication required."


def get_current_user(
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> User:
    session = validate_session(db, session_token)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=AUTHENTICATION_ERROR,
        )

    # This dependency runs before the read-only route, so this commits only the
    # session activity update made by validate_session().
    db.commit()
    return session.user


def get_active_employee(current_user: User, db: Session) -> Employee:
    employee = (
        db.get(Employee, current_user.employee_id)
        if current_user.employee_id is not None
        else None
    )
    if employee is None or not employee.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An active employee account is required.",
        )
    return employee


def require_employee(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Employee:
    if current_user.role != "employee":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee access required.",
        )
    return get_active_employee(current_user, db)


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Require an authenticated administrator and return that User."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )

    return current_user


def require_trusted_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if not is_trusted_frontend_origin(origin):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Request origin is not allowed.",
        )
