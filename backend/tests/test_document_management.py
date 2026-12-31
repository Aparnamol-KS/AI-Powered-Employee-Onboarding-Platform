from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base
from backend.app.models import CompanyDocument
from backend.app.models.company_document import KnowledgeIndexGeneration
from backend.app.services.knowledge_index import load_published_store
from backend.app.services.document_management import (
    DOCUMENT_SIZE_LIMIT,
    DocumentManagementError,
    DocumentProcessingError,
    delete_company_document,
    rebuild_company_index,
    upload_company_document,
)
from backend.app.services.embedding_service import EMBEDDING_DIMENSION, MODEL_NAME, MODEL_REVISION
from backend.app.services.vector_store import VectorStore


class FakeEmbeddingService:
    model_name = MODEL_NAME
    model_revision = MODEL_REVISION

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
        f"sqlite:///{tmp_path / 'documents.sqlite'}",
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
            visibility="management",
        )
        first_key = document.file_key
        first_snapshot = db.get(KnowledgeIndexGeneration, 1).snapshot_name
        assert document.status == "completed"
        assert document.visibility == "management"
        assert load_published_store(db, store).search("setup", top_k=5)

        replaced = upload_company_document(
            db,
            store,
            filename="GUIDE.txt",
            media_type="text/plain",
            content=b"Updated version of the setup guide.",
        )

        assert replaced.id == document.id
        assert replaced.visibility == "management"
        assert replaced.file_key != first_key
        assert not (upload_root / first_key).exists()
        assert db.get(KnowledgeIndexGeneration, 1).snapshot_name != first_snapshot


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
        old_snapshot = db.get(KnowledgeIndexGeneration, 1).snapshot_name
        old_results = load_published_store(db, store).search("working", top_k=5)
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
        assert db.get(KnowledgeIndexGeneration, 1).snapshot_name == old_snapshot
        assert load_published_store(db, store).search("working", top_k=5) == old_results


def test_delete_commits_generation_without_document_and_reclaims_file(document_context) -> None:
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
        assert all(result.chunk.document_name != "guide.txt" for result in load_published_store(db, store).search("managed", top_k=5))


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


def test_identical_upload_keeps_generation_and_updates_permissions(document_context):
    factory, store, embeddings, _ = document_context
    with factory() as db:
        original = upload_company_document(
            db, store, filename="guide.txt", media_type="text/plain",
            content=b"Same text.", visibility="company",
        )
        key = original.file_key
        generation = db.get(KnowledgeIndexGeneration, 1).snapshot_name
        embeddings.fail = True

        replacement = upload_company_document(
            db, store, filename="guide.txt", media_type="text/plain",
            content=b"Same text.", visibility="admin",
        )

        assert replacement.file_key == key
        assert replacement.visibility == "admin"
        assert db.get(KnowledgeIndexGeneration, 1).snapshot_name == generation


@pytest.mark.parametrize("failure", ["before-commit", "interrupted", "response-lost"])
def test_commit_failure_or_interruption_recovers_from_committed_generation(
    document_context, monkeypatch, failure,
):
    factory, store, embeddings, uploads = document_context
    with factory() as db:
        original = upload_company_document(
            db, store, filename="guide.txt", media_type="text/plain", content=b"Original.",
        )
        original_key = original.file_key
        original_snapshot = db.get(KnowledgeIndexGeneration, 1).snapshot_name
        original_reader = load_published_store(db, store)

    with factory() as db:
        commit = db.commit

        def fail_commit():
            db.flush()
            with factory() as reader:
                assert reader.get(KnowledgeIndexGeneration, 1).snapshot_name == original_snapshot
                assert reader.scalar(select(CompanyDocument)).file_key == original_key
            if failure == "response-lost":
                commit()
            if failure == "interrupted":
                raise KeyboardInterrupt()
            raise RuntimeError("mock publication failure")

        monkeypatch.setattr(db, "commit", fail_commit)
        expected_error = KeyboardInterrupt if failure == "interrupted" else DocumentProcessingError
        with pytest.raises(expected_error):
            upload_company_document(
                db, store, filename="guide.txt", media_type="text/plain", content=b"Replacement.",
            )

    restarted_store = VectorStore(store.index_dir, embeddings)
    expected_text = "Replacement." if failure == "response-lost" else "Original."
    with factory() as db:
        restarted_reader = load_published_store(db, restarted_store)
        assert expected_text in {hit.chunk.text for hit in restarted_reader.search("setup")}
        assert (uploads / db.scalar(select(CompanyDocument)).file_key).is_file()
        rebuild_company_index(db, restarted_store)

    assert len(list(store.index_dir.glob("snapshot-managed-*"))) == 1
    assert len(list(uploads.iterdir())) == 1
    assert "Original." in {hit.chunk.text for hit in original_reader.search("setup")}
