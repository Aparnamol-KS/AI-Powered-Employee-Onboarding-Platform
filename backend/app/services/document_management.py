from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import threading
import uuid
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from sqlalchemy import BigInteger, bindparam, select, text
from sqlalchemy.orm import Session

from backend.app.models import CompanyDocument
from backend.app.models.company_document import KnowledgeIndexGeneration
from backend.app.schemas.company_document import DocumentVisibility
from backend.app.services.document_chunker import chunk_documents
from backend.app.services.document_loader import (
    DEFAULT_DOCUMENTS_ROOT,
    DOCUMENT_SIZE_LIMIT,
    MAX_DOCX_XML_BYTES,
    MAX_EXTRACTED_CHARS,
    DocumentLoadError,
    LoadedDocument,
    load_document,
    load_documents,
)
from backend.app.services.knowledge_index import snapshot_load_lock
from backend.app.services.vector_store import (
    MANAGED_SNAPSHOT_PREFIX,
    MANAGED_TEMP_PREFIX,
    VectorStore,
    sync_directory,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DOCUMENT_UPLOAD_ROOT = PROJECT_ROOT / "data" / "document_uploads"
ALLOWED_MEDIA_TYPES = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    },
    ".txt": {"text/plain"},
}

logger = logging.getLogger(__name__)
_document_update_lock = threading.RLock()
_POSTGRES_DOCUMENT_INDEX_LOCK = 762_918_402_107


class DocumentManagementError(ValueError):
    """Raised for invalid uploads or a failed document/index operation."""


class DocumentProcessingError(RuntimeError):
    """Raised when extraction, embedding, indexing, or persistence fails."""


def _validate_upload(filename: str, media_type: str | None, content: bytes) -> tuple[str, str]:
    if not filename or Path(filename.replace("\\", "/")).name != filename:
        raise DocumentManagementError("Use a filename without directory paths.")
    if len(filename) > 255:
        raise DocumentManagementError("The filename is too long.")
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_MEDIA_TYPES:
        raise DocumentManagementError("Upload a PDF, DOCX, or TXT document.")
    if not content:
        raise DocumentManagementError("The document is empty.")
    if len(content) > DOCUMENT_SIZE_LIMIT:
        raise DocumentManagementError("The document exceeds the 10 MiB size limit.")

    normalized_type = (media_type or "").split(";", maxsplit=1)[0].strip().lower()
    if normalized_type and normalized_type not in ALLOWED_MEDIA_TYPES[extension] | {"application/octet-stream"}:
        raise DocumentManagementError("The file type does not match its extension.")
    if extension == ".pdf" and not content.startswith(b"%PDF-"):
        raise DocumentManagementError("The file is not a valid PDF document.")
    if extension == ".txt":
        try:
            if len(content.decode("utf-8")) > MAX_EXTRACTED_CHARS:
                raise DocumentManagementError("The text document exceeds the extraction limit.")
        except UnicodeDecodeError as exc:
            raise DocumentManagementError("Text documents must use UTF-8 encoding.") from exc
    if extension == ".docx":
        try:
            import io

            with ZipFile(io.BytesIO(content)) as archive:
                try:
                    document_entry = archive.getinfo("word/document.xml")
                except KeyError as exc:
                    raise DocumentManagementError("The DOCX document is missing its main content.") from exc
                if document_entry.file_size > MAX_DOCX_XML_BYTES:
                    raise DocumentManagementError("The DOCX document expands beyond the safe size limit.")
                if document_entry.is_dir():
                    raise DocumentManagementError("The DOCX document is missing its main content.")
        except BadZipFile as exc:
            raise DocumentManagementError("The file is not a valid DOCX document.") from exc

    normalized_name = filename.strip().casefold()
    if not normalized_name:
        raise DocumentManagementError("The filename is invalid.")
    return extension, normalized_name


def _stored_path(file_key: str) -> Path:
    if Path(file_key).name != file_key:
        raise DocumentManagementError("Stored document key is invalid.")
    path = (DOCUMENT_UPLOAD_ROOT / file_key).resolve()
    if path.parent != DOCUMENT_UPLOAD_ROOT.resolve():
        raise DocumentManagementError("Stored document path is invalid.")
    return path


def _acquire_index_writer_lock(db: Session) -> None:
    """Serialize knowledge-index changes across app workers on PostgreSQL."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(:lock_id)").bindparams(
                bindparam("lock_id", type_=BigInteger())
            ),
            {"lock_id": _POSTGRES_DOCUMENT_INDEX_LOCK},
        )


def _loaded_uploaded_document(record: CompanyDocument) -> list[LoadedDocument]:
    if not record.file_key:
        raise DocumentManagementError("The stored document file is unavailable.")
    path = _stored_path(record.file_key)
    if not path.is_file():
        raise DocumentManagementError("The stored document file is unavailable.")
    return [
        replace(document, document_name=record.document_name)
        for document in load_document(path, DOCUMENT_UPLOAD_ROOT.parent)
    ]


def _prepare_index(
    db: Session,
    vector_store: VectorStore,
    *,
    exclude_id: int | None = None,
    uploaded: tuple[LoadedDocument, ...] = (),
) -> str:
    loaded = load_documents(DEFAULT_DOCUMENTS_ROOT)
    statement = select(CompanyDocument).where(CompanyDocument.status == "completed")
    if exclude_id is not None:
        statement = statement.where(CompanyDocument.id != exclude_id)
    for record in db.scalars(statement.order_by(CompanyDocument.id)):
        loaded.extend(_loaded_uploaded_document(record))
    loaded.extend(uploaded)
    candidate = VectorStore(
        index_dir=vector_store.index_dir,
        embedding_service=vector_store.embedding_service,
    )
    candidate.build_index(chunk_documents(loaded))
    return candidate.prepare_snapshot(managed=True)


def _set_generation(db: Session, snapshot_name: str) -> None:
    generation = db.get(KnowledgeIndexGeneration, 1)
    if generation is None:
        db.add(KnowledgeIndexGeneration(id=1, snapshot_name=snapshot_name))
    else:
        generation.snapshot_name = snapshot_name


def _cleanup_after_publication(db: Session, vector_store: VectorStore) -> None:
    """Reclaim abandoned and retired files, using the current committed state."""
    try:
        _acquire_index_writer_lock(db)
        with snapshot_load_lock:
            active = db.scalar(
                select(KnowledgeIndexGeneration.snapshot_name)
                .where(KnowledgeIndexGeneration.id == 1)
                .with_for_update()
            )
            if active is None:
                return
            for path in vector_store.index_dir.iterdir():
                managed = path.name.startswith((MANAGED_SNAPSHOT_PREFIX, MANAGED_TEMP_PREFIX))
                if managed and path.name != active and path.is_dir() and not path.is_symlink():
                    try:
                        shutil.rmtree(path)
                    except OSError:
                        logger.warning("A retired knowledge snapshot could not be removed.")

            if DOCUMENT_UPLOAD_ROOT.is_dir():
                active_files = set(db.scalars(select(CompanyDocument.file_key)))
                for path in DOCUMENT_UPLOAD_ROOT.iterdir():
                    if path.name in active_files or not re.fullmatch(
                        r"[0-9a-f]{32}[.](pdf|docx|txt)", path.name
                    ):
                        continue
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        logger.warning("An unreferenced document file could not be removed.")
    except Exception:
        logger.exception("Knowledge index cleanup failed.")
    finally:
        db.rollback()


def _write_staged_file(file_key: str, content: bytes) -> Path:
    DOCUMENT_UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
    path = _stored_path(file_key)
    try:
        with path.open("xb") as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        sync_directory(DOCUMENT_UPLOAD_ROOT)
        sync_directory(DOCUMENT_UPLOAD_ROOT.parent)
    except OSError as exc:
        path.unlink(missing_ok=True)
        raise DocumentProcessingError("The document could not be stored safely.") from exc
    return path


def _matches_stored_source(file_key: str, content: bytes) -> bool:
    try:
        with _stored_path(file_key).open("rb") as source:
            return source.read(len(content) + 1) == content
    except OSError:
        return False


def _record_failed_upload(
    db: Session,
    filename: str,
    normalized_name: str,
    media_type: str,
    previous_key: str | None,
) -> None:
    try:
        _acquire_index_writer_lock(db)
        record = db.scalar(
            select(CompanyDocument).where(CompanyDocument.normalized_name == normalized_name)
        )
        if record is None:
            db.add(CompanyDocument(
                document_name=filename,
                normalized_name=normalized_name,
                media_type=media_type,
                status="failed",
                last_error="Processing failed. Upload the document again to retry.",
            ))
        elif record.file_key == previous_key:
            record.last_error = "Replacement failed. Upload the document again to retry."
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Could not record the failed document upload.")


def upload_company_document(
    db: Session,
    vector_store: VectorStore,
    *,
    filename: str,
    media_type: str | None,
    content: bytes,
    visibility: DocumentVisibility | None = None,
) -> CompanyDocument:
    extension, normalized_name = _validate_upload(filename, media_type, content)
    stored_media_type = next(iter(ALLOWED_MEDIA_TYPES[extension]))
    digest = hashlib.sha256(content).hexdigest()
    previous_key = None
    staged_path = None
    commit_attempted = False

    with _document_update_lock:
        try:
            _acquire_index_writer_lock(db)
            record = db.scalar(
                select(CompanyDocument).where(CompanyDocument.normalized_name == normalized_name)
            )
            previous_key = record.file_key if record is not None else None
            if (
                record is not None
                and record.status == "completed"
                and record.sha256 == digest
                and previous_key
                and _matches_stored_source(previous_key, content)
            ):
                # Visibility is checked from the database on every retrieval.
                if visibility is not None:
                    record.visibility = visibility
                record.last_error = None
                commit_attempted = True
                db.commit()
                return record

            file_key = f"{uuid.uuid4().hex}{extension}"
            staged_path = _write_staged_file(file_key, content)
            if record is None:
                record = CompanyDocument(normalized_name=normalized_name)
                db.add(record)
            record.document_name = filename
            record.media_type = stored_media_type
            record.uploaded_at = datetime.now(timezone.utc)
            if visibility is not None:
                record.visibility = visibility
            record.file_key = file_key
            record.file_size = len(content)
            record.sha256 = digest
            record.last_error = None
            record.status = "completed"
            db.flush()
            try:
                uploaded = tuple(_loaded_uploaded_document(record))
            except DocumentLoadError as exc:
                raise DocumentManagementError("The document could not be extracted within supported limits.") from exc
            snapshot_name = _prepare_index(
                db, vector_store, exclude_id=record.id, uploaded=uploaded
            )
            _set_generation(db, snapshot_name)
            commit_attempted = True
            db.commit()
        except Exception as exc:
            db.rollback()
            # A commit error can mean that PostgreSQL committed but the response
            # was lost. Keep staged files until cleanup can check committed state.
            if staged_path is not None and not commit_attempted:
                try:
                    staged_path.unlink(missing_ok=True)
                except OSError:
                    logger.warning("A failed company document upload file could not be removed.")
            if not commit_attempted:
                _record_failed_upload(db, filename, normalized_name, stored_media_type, previous_key)
            if isinstance(exc, DocumentManagementError):
                raise
            logger.exception("Company document upload or indexing failed.")
            raise DocumentProcessingError("Could not publish the document update.") from exc

        _cleanup_after_publication(db, vector_store)
        return record


def list_company_documents(db: Session) -> list[CompanyDocument]:
    return list(
        db.scalars(
            select(CompanyDocument).order_by(
                CompanyDocument.uploaded_at.desc(),
                CompanyDocument.id.desc(),
            )
        ).all()
    )


def get_company_document(db: Session, document_id: int) -> CompanyDocument | None:
    return db.get(CompanyDocument, document_id)


def delete_company_document(
    db: Session,
    vector_store: VectorStore,
    document_id: int,
) -> bool:
    with _document_update_lock:
        try:
            _acquire_index_writer_lock(db)
            record = db.get(CompanyDocument, document_id)
            if record is None:
                db.rollback()
                return False
            snapshot_name = _prepare_index(db, vector_store, exclude_id=document_id)
            db.delete(record)
            _set_generation(db, snapshot_name)
            db.commit()
        except Exception as exc:
            db.rollback()
            logger.exception("Company document deletion or reindexing failed.")
            raise DocumentProcessingError("Could not publish the document deletion.") from exc

        _cleanup_after_publication(db, vector_store)
        return True


def rebuild_company_index(db: Session, vector_store: VectorStore) -> None:
    with _document_update_lock:
        try:
            _acquire_index_writer_lock(db)
            _set_generation(db, _prepare_index(db, vector_store))
            db.commit()
        except Exception as exc:
            db.rollback()
            logger.exception("Company knowledge rebuild failed.")
            raise DocumentProcessingError("Could not rebuild the knowledge index.") from exc
        _cleanup_after_publication(db, vector_store)
