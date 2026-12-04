from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlsplit

_LOCAL_DEVELOPMENT_ORIGINS = frozenset(
    {"http://localhost:5173", "http://127.0.0.1:5173"}
)


@dataclass(frozen=True)
class AuthSettings:
    environment: str
    session_cookie_secure: bool
    trusted_frontend_origins: frozenset[str]


def _parse_bool(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError("SESSION_COOKIE_SECURE must be a boolean value.")


def _normalize_origin(value: str) -> str:
    origin = value.strip().rstrip("/")
    parsed = urlsplit(origin)
    if (
        origin == "*"
        or parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.path
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
    ):
        raise ValueError("TRUSTED_FRONTEND_ORIGINS must contain exact HTTP(S) origins.")

    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def get_auth_settings() -> AuthSettings:
    environment = os.getenv("ONBOARDIQ_ENV", "development").strip().lower()
    is_production = environment in {"prod", "production"}
    secure_value = os.getenv("SESSION_COOKIE_SECURE")
    secure_cookie = (
        _parse_bool(secure_value)
        if secure_value is not None
        else environment in {"prod", "production"}
    )
    if is_production and not secure_cookie:
        raise ValueError("SESSION_COOKIE_SECURE must be true in production.")

    configured_origins = os.getenv("TRUSTED_FRONTEND_ORIGINS")
    if configured_origins is None:
        origins = (
            _LOCAL_DEVELOPMENT_ORIGINS
            if environment in {"dev", "development", "local"}
            else frozenset()
        )
    else:
        origins = frozenset(
            _normalize_origin(origin)
            for origin in configured_origins.split(",")
            if origin.strip()
        )

    return AuthSettings(
        environment=environment,
        session_cookie_secure=secure_cookie,
        trusted_frontend_origins=origins,
    )


def is_trusted_frontend_origin(origin: str | None) -> bool:
    if not origin:
        return False

    try:
        normalized_origin = _normalize_origin(origin)
    except ValueError:
        return False

    return normalized_origin in get_auth_settings().trusted_frontend_origins
