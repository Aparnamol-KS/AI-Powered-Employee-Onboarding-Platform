from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import get_auth_settings
from backend.app.dependencies.auth import (
    AUTHENTICATION_ERROR,
    SESSION_COOKIE_NAME,
    get_current_user,
    require_trusted_origin,
)
from backend.app.database import get_db
from backend.app.models import User
from backend.app.schemas.auth import (
    AuthActionResponse,
    CurrentUserResponse,
    LoginRequest,
)
from backend.app.services.password_service import verify_password
from backend.app.services.session_service import (
    SESSION_ABSOLUTE_LIFETIME,
    create_session,
    revoke_session,
)

router = APIRouter(prefix="/auth", tags=["authentication"])
COOKIE_PATH = "/"
COOKIE_SAMESITE = "lax"


def _set_session_cookie(response: Response, token: str) -> None:
    settings = get_auth_settings()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=COOKIE_SAMESITE,
        path=COOKIE_PATH,
        max_age=int(SESSION_ABSOLUTE_LIFETIME.total_seconds()),
    )


def _clear_session_cookie(response: Response) -> None:
    settings = get_auth_settings()
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path=COOKIE_PATH,
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite=COOKIE_SAMESITE,
    )


@router.post(
    "/login",
    response_model=AuthActionResponse,
    dependencies=[Depends(require_trusted_origin)],
)
def login(
    credentials: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthActionResponse:
    normalized_email = credentials.email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if (
        user is None
        or not user.is_active
        or not verify_password(credentials.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=AUTHENTICATION_ERROR,
        )

    token = create_session(db, user)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    _set_session_cookie(response, token)
    return AuthActionResponse(message="Login successful.")


@router.post(
    "/logout",
    response_model=AuthActionResponse,
    dependencies=[Depends(require_trusted_origin)],
)
def logout(
    response: Response,
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> AuthActionResponse:
    if session_token and revoke_session(db, session_token):
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise

    _clear_session_cookie(response)
    return AuthActionResponse(message="Logout successful.")


@router.get("/me", response_model=CurrentUserResponse)
def get_authenticated_user(
    current_user: User = Depends(get_current_user),
) -> User:
    return current_user
