import pytest

from backend.app.config import get_auth_settings


def test_production_cookie_is_secure_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONBOARDIQ_ENV", "production")
    monkeypatch.delenv("SESSION_COOKIE_SECURE", raising=False)

    assert get_auth_settings().session_cookie_secure is True


def test_production_rejects_explicit_insecure_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONBOARDIQ_ENV", "production")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "false")

    with pytest.raises(ValueError, match="must be true in production"):
        get_auth_settings()


def test_development_can_use_http_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONBOARDIQ_ENV", "development")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "false")

    assert get_auth_settings().session_cookie_secure is False
