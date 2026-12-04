from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.dependencies.auth import get_current_user
from backend.app.main import app


@pytest.fixture
def document_api_context():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_db
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
        engine.dispose()


def test_employee_cannot_list_or_upload_company_documents(
    document_api_context,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "backend.app.dependencies.auth.is_trusted_frontend_origin",
        lambda _origin: True,
    )
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=7,
        role="employee",
        employee_id=12,
    )
    with TestClient(app, headers={"Origin": "http://localhost:5173"}) as client:
        listing = client.get("/admin/documents")
        upload = client.post(
            "/admin/documents",
            files={"file": ("policy.txt", b"private policy", "text/plain")},
        )

    assert listing.status_code == 403
    assert upload.status_code == 403


def test_admin_can_list_company_documents(document_api_context) -> None:
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1,
        role="admin",
        employee_id=None,
    )
    with TestClient(app) as client:
        response = client.get("/admin/documents")

    assert response.status_code == 200
    assert response.json() == []


def test_unauthenticated_user_cannot_list_company_documents(document_api_context) -> None:
    def reject_authentication():
        raise HTTPException(status_code=401, detail="Authentication required.")

    app.dependency_overrides[get_current_user] = reject_authentication
    with TestClient(app) as client:
        response = client.get("/admin/documents")

    assert response.status_code == 401
