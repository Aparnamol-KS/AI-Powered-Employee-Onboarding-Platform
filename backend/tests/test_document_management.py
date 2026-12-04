from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base
from backend.app.models import CompanyDocument
from backend.app.services.document_management import (
    DOCUMENT_SIZE_LIMIT,
    DocumentManagementError,
    DocumentProcessingError,
    delete_company_document,
    upload_company_document,
)
from backend.app.services.embedding_service import EMBEDDING_DIMENSION
from backend.app.services.vector_store import VectorStore


class FakeEmbeddingService:
    def __init__(self) -> None:
        self.fail = False

    def encode_chunks(self, chunks):
        if self.fail:
            raise RuntimeError("simulated embedding failure")
        values = np.zeros((len(chunks), EMBEDDING_DIMENSION), dtype=np.float32)
        if len(chunks):
            values[:, 0] = 1.0
        return values

    def encode_query(self, query):
        values = np.zeros((1, EMBEDDING_DIMENSION), dtype=np.float32)
        values[0, 0] = 1.0
        return values


@pytest.fixture
def document_context(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from backend.app.services import document_management

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    data_root = tmp_path / "data"
    upload_root = data_root / "document_uploads"
    static_root = data_root / "documents"
    static_root.mkdir(parents=True)
    (static_root / "policy.txt").write_text("Static policy stays available.", encoding="utf-8")
    monkeypatch.setattr(document_management, "DOCUMENT_UPLOAD_ROOT", upload_root)
    monkeypatch.setattr(document_management, "DEFAULT_DOCUMENTS_ROOT", static_root)
    embeddings = FakeEmbeddingService()
    store = VectorStore(tmp_path / "vector_store", embeddings)
    store.build_index([])
    store.save()
    try:
        yield factory, store, embeddings, upload_root
    finally:
        engine.dispose()


def test_upload_indexes_document_and_replacement_preserves_metadata(document_context) -> None:
    factory, store, _, upload_root = document_context
    with factory() as db:
        document = upload_company_document(
            db,
            store,
            filename="guide.txt",
            media_type="text/plain",
            content=b"First version of the setup guide.",
        )
        first_key = document.file_key
        first_snapshot = store.current_snapshot()
        assert document.status == "completed"
        assert store.search("setup", top_k=5)

        replaced = upload_company_document(
            db,
            store,
            filename="GUIDE.txt",
            media_type="text/plain",
            content=b"Updated version of the setup guide.",
        )

        assert replaced.id == document.id
        assert replaced.file_key != first_key
        assert not (upload_root / first_key).exists()
        assert store.current_snapshot() != first_snapshot


def test_failed_replacement_keeps_previous_file_and_index(document_context) -> None:
    factory, store, embeddings, upload_root = document_context
    with factory() as db:
        document = upload_company_document(
            db,
            store,
            filename="guide.txt",
            media_type="text/plain",
            content=b"Working original.",
        )
        old_file = upload_root / document.file_key
        old_snapshot = store.current_snapshot()
        old_results = store.search("working", top_k=5)
        embeddings.fail = True

        with pytest.raises(DocumentProcessingError):
            upload_company_document(
                db,
                store,
                filename="guide.txt",
                media_type="text/plain",
                content=b"Replacement that cannot be indexed.",
            )

        current = db.scalar(select(CompanyDocument).where(CompanyDocument.id == document.id))
        assert current.status == "completed"
        assert current.file_key == document.file_key
        assert current.last_error is not None
        assert old_file.exists()
        assert store.current_snapshot() == old_snapshot
        assert store.search("working", top_k=5) == old_results


def test_delete_activates_index_without_document_before_removing_file(document_context) -> None:
    factory, store, _, upload_root = document_context
    with factory() as db:
        document = upload_company_document(
            db,
            store,
            filename="guide.txt",
            media_type="text/plain",
            content=b"Managed document text.",
        )
        stored_file = upload_root / document.file_key

        assert delete_company_document(db, store, document.id)

        assert db.get(CompanyDocument, document.id) is None
        assert not stored_file.exists()
        assert all(result.chunk.document_name != "guide.txt" for result in store.search("managed", top_k=5))


@pytest.mark.parametrize(
    ("filename", "media_type", "content"),
    [
        ("script.exe", "application/octet-stream", b"not a document"),
        ("file.pdf", "text/plain", b"%PDF-1.7 fake"),
        ("file.txt", "text/plain", b"\xff"),
        ("../outside.txt", "text/plain", b"text"),
    ],
)
def test_upload_rejects_invalid_type_or_path(
    document_context,
    filename: str,
    media_type: str,
    content: bytes,
) -> None:
    factory, store, _, _ = document_context
    with factory() as db, pytest.raises(DocumentManagementError):
        upload_company_document(
            db,
            store,
            filename=filename,
            media_type=media_type,
            content=content,
        )


def test_upload_rejects_oversized_document(document_context) -> None:
    factory, store, _, _ = document_context
    with factory() as db, pytest.raises(DocumentManagementError, match="10 MiB"):
        upload_company_document(
            db,
            store,
            filename="large.txt",
            media_type="text/plain",
            content=b"x" * (DOCUMENT_SIZE_LIMIT + 1),
        )
