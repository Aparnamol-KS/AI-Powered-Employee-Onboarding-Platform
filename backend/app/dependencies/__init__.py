"""FastAPI dependencies shared by application routes."""

from backend.app.dependencies.auth import get_current_user, require_admin

__all__ = ["get_current_user", "require_admin"]
