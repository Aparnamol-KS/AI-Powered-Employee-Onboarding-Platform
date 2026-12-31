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
from backend.app.models import CompanyDocument, Employee
from backend.app.models.company_document import KnowledgeIndexGeneration
from backend.app.routes.knowledge import get_answer_generation_service, get_vector_store
from backend.app.services import document_management, knowledge_retrieval
from backend.app.services.answer_generation import AnswerGenerationService
from backend.app.services.vector_store import VectorStore
from backend.tests.test_answer_generation import fake_client_for
from backend.tests.test_document_management import FakeEmbeddingService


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
        yield factory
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


def test_upload_body_limit_applies_before_multipart_parser(document_api_context, monkeypatch):
    monkeypatch.setattr("backend.app.routes.company_documents.MAX_MULTIPART_BYTES", 200)
    headers = {"content-type": "multipart/form-data; boundary=test"}
    prefix = b'--test\r\nContent-Disposition: form-data; name="file"; filename="guide.txt"\r\n\r\n'
    payload = prefix + b"x" * 201 + b"\r\n--test--\r\n"

    with TestClient(app) as client:
        declared = client.post("/admin/documents", headers=headers, content=payload)
        streamed = client.post(
            "/admin/documents", headers=headers,
            content=iter([prefix, b"x" * 150, b"\r\n--test--\r\n"]),
        )

    assert declared.status_code == streamed.status_code == 413


def test_admin_rebuild_from_missing_and_corrupt_snapshots_keeps_permissions(
    document_api_context, monkeypatch, tmp_path,
):
    factory = document_api_context
    bundled = tmp_path / "documents"
    bundled.mkdir()
    (bundled / "handbook.txt").write_text("Public handbook.", encoding="utf-8")
    uploads = tmp_path / "document_uploads"
    uploads.mkdir()
    file_key = "a" * 32 + ".txt"
    (uploads / file_key).write_text("Restricted operations instructions.", encoding="utf-8")
    monkeypatch.setattr(document_management, "DOCUMENT_UPLOAD_ROOT", uploads)
    monkeypatch.setattr(document_management, "DEFAULT_DOCUMENTS_ROOT", bundled)
    monkeypatch.setattr(knowledge_retrieval, "DEFAULT_DOCUMENTS_ROOT", bundled)
    monkeypatch.setenv("TRUSTED_FRONTEND_ORIGINS", "http://testserver")

    with factory() as db:
        employee = Employee(name="Employee", email="worker@example.test", role="Engineer", department="IT")
        db.add(employee)
        db.add(CompanyDocument(
            document_name="restricted.txt",
            normalized_name="restricted.txt",
            file_key=file_key,
            media_type="text/plain",
            status="completed",
            visibility="admin",
        ))
        db.flush()
        employee_id = employee.id
        db.commit()

    store = VectorStore(tmp_path / "index", FakeEmbeddingService())
    groq = fake_client_for()
    app.dependency_overrides[get_vector_store] = lambda: store
    app.dependency_overrides[get_answer_generation_service] = lambda: AnswerGenerationService(groq_client=groq)
    employee_user = SimpleNamespace(id=10, role="employee", employee_id=employee_id)
    admin_user = SimpleNamespace(id=11, role="admin", employee_id=None)

    with TestClient(app, headers={"Origin": "http://testserver"}) as client:
        app.dependency_overrides[get_current_user] = lambda: employee_user
        assert client.post("/admin/documents/rebuild").status_code == 403
        assert client.post("/knowledge/ask", json={"question": "What is the policy?"}).status_code == 503

        app.dependency_overrides[get_current_user] = lambda: admin_user
        assert client.post("/admin/documents/rebuild").status_code == 204
        with factory() as db:
            first_snapshot = db.get(KnowledgeIndexGeneration, 1).snapshot_name
        (store.index_dir / first_snapshot / "index.faiss").write_bytes(b"corrupt")
        assert client.post("/knowledge/ask", json={"question": "What is the policy?"}).status_code == 503

        assert client.post("/admin/documents/rebuild").status_code == 204
        assert not (store.index_dir / first_snapshot).exists()
        app.dependency_overrides[get_current_user] = lambda: employee_user
        result = client.post("/knowledge/ask", json={"question": "What is the policy?"})

    assert result.status_code == 200, result.text
    assert result.json()["sources"][0]["document_name"] == "handbook.txt"
    assert len(groq.calls) == 1
    assert "Restricted operations instructions" not in groq.calls[0]["messages"][1]["content"]
