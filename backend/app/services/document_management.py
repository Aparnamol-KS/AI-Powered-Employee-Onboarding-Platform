from __future__ import annotations

import hashlib
import logging
import os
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
from backend.app.services.document_chunker import chunk_documents
from backend.app.services.document_loader import (
    DEFAULT_DOCUMENTS_ROOT,
    load_document,
    load_documents,
)
from backend.app.services.vector_store import VectorStore, VectorStoreError

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DOCUMENT_UPLOAD_ROOT = PROJECT_ROOT / "data" / "document_uploads"
DOCUMENT_SIZE_LIMIT = 10 * 1024 * 1024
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
            content.decode("utf-8")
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
                if document_entry.file_size > 50 * 1024 * 1024:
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


def _acquire_shared_index_lock(db: Session) -> None:
    """Serialize knowledge-index changes across app workers on PostgreSQL."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(:lock_id)").bindparams(
                bindparam("lock_id", type_=BigInteger())
            ),
            {"lock_id": _POSTGRES_DOCUMENT_INDEX_LOCK},
        )


def _loaded_uploaded_document(record: CompanyDocument):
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
    include_record: CompanyDocument | None = None,
    exclude_id: int | None = None,
) -> str:
    try:
        loaded = load_documents(DEFAULT_DOCUMENTS_ROOT)
        statement = select(CompanyDocument).where(CompanyDocument.status == "completed")
        if exclude_id is not None:
            statement = statement.where(CompanyDocument.id != exclude_id)
        records = list(db.scalars(statement.order_by(CompanyDocument.id)).all())
        if include_record is not None:
            records.append(include_record)
        for record in records:
            loaded.extend(_loaded_uploaded_document(record))
        candidate = VectorStore(
            index_dir=vector_store.index_dir,
            embedding_service=vector_store.embedding_service,
        )
        candidate.build_index(chunk_documents(loaded))
        return candidate.prepare_snapshot()
    except Exception as exc:
        raise DocumentProcessingError(
            "Document processing or knowledge indexing failed."
        ) from exc


def _write_staged_file(file_key: str, content: bytes) -> Path:
    DOCUMENT_UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
    path = _stored_path(file_key)
    try:
        with path.open("xb") as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
    except OSError as exc:
        path.unlink(missing_ok=True)
        raise DocumentProcessingError("The document could not be stored safely.") from exc
    return path


def upload_company_document(
    db: Session,
    vector_store: VectorStore,
    *,
    filename: str,
    media_type: str | None,
    content: bytes,
) -> CompanyDocument:
    extension, normalized_name = _validate_upload(filename, media_type, content)
    stored_media_type = next(iter(ALLOWED_MEDIA_TYPES[extension]))
    new_file_key = f"{uuid.uuid4().hex}{extension}"
    staged_path: Path | None = None
    previous_snapshot: str | None = None
    activated_snapshot: str | None = None

    with _document_update_lock:
        try:
            _acquire_shared_index_lock(db)
            previous_snapshot = vector_store.current_snapshot()
            existing = db.scalar(
                select(CompanyDocument)
                .where(CompanyDocument.normalized_name == normalized_name)
                .with_for_update()
            )
            previous_file_key = existing.file_key if existing is not None else None
            staged_path = _write_staged_file(new_file_key, content)

            if existing is None:
                record = CompanyDocument(
                    document_name=filename,
                    normalized_name=normalized_name,
                    media_type=stored_media_type,
                    status="processing",
                    uploaded_at=datetime.now(timezone.utc),
                )
                db.add(record)
                db.flush()
            else:
                record = existing
                record.document_name = filename
                record.media_type = stored_media_type
                record.status = "processing"
                record.uploaded_at = datetime.now(timezone.utc)
            record.file_key = new_file_key
            record.file_size = len(content)
            record.sha256 = hashlib.sha256(content).hexdigest()
            record.last_error = None
            db.flush()

            new_snapshot = _prepare_index(db, vector_store, include_record=record)
            vector_store.activate_snapshot(new_snapshot)
            activated_snapshot = new_snapshot
            vector_store.load()
            record.status = "completed"
            db.commit()
        except Exception as exc:
            db.rollback()
            if activated_snapshot is not None:
                try:
                    vector_store.activate_snapshot(previous_snapshot)
                    if previous_snapshot is not None:
                        vector_store.load()
                except VectorStoreError:
                    logger.exception("Could not restore the previous knowledge index after upload failure.")
            if staged_path is not None:
                try:
                    staged_path.unlink(missing_ok=True)
                except OSError:
                    logger.warning("A failed company document upload file could not be cleaned up.")

            # Retain a failed first upload so an administrator can see and retry it.
            if "existing" in locals() and existing is None:
                try:
                    failed = CompanyDocument(
                        document_name=filename,
                        normalized_name=normalized_name,
                        media_type=stored_media_type,
                        file_size=len(content),
                        sha256=hashlib.sha256(content).hexdigest(),
                        status="failed",
                        last_error="Processing failed. Upload the document again to retry.",
                    )
                    db.add(failed)
                    db.commit()
                except Exception:
                    db.rollback()
                    logger.exception("Could not record a failed document upload.")
            elif "existing" in locals() and existing is not None:
                try:
                    prior = db.get(CompanyDocument, existing.id)
                    if prior is not None:
                        prior.last_error = "Replacement failed; the previous version remains active."
                        db.commit()
                except Exception:
                    db.rollback()
                    logger.exception("Could not record a failed document replacement.")

            logger.exception("Company document upload or indexing failed.")
            if isinstance(exc, DocumentManagementError):
                raise
            raise DocumentProcessingError(
                "Document processing or knowledge indexing failed. The previous version was preserved."
            ) from exc

        if previous_file_key and previous_file_key != new_file_key:
            try:
                _stored_path(previous_file_key).unlink(missing_ok=True)
            except OSError:
                logger.warning("A replaced company document file could not be removed.")
                try:
                    record.last_error = (
                        "Replacement is active, but cleanup of the previous file is pending."
                    )
                    db.commit()
                except Exception:
                    db.rollback()
                    logger.exception("Could not record pending cleanup of a replaced document.")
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
        previous_snapshot: str | None = None
        activated_snapshot: str | None = None
        old_file: Path | None = None
        backup_file: Path | None = None
        source_removed = False
        try:
            _acquire_shared_index_lock(db)
            record = db.scalar(
                select(CompanyDocument)
                .where(CompanyDocument.id == document_id)
                .with_for_update()
            )
            if record is None:
                db.rollback()
                return False

            old_file = _stored_path(record.file_key) if record.file_key else None
            backup_file = (
                old_file.with_name(f".rollback-{uuid.uuid4().hex}{old_file.suffix}")
                if old_file is not None
                else None
            )
            previous_snapshot = vector_store.current_snapshot()
            new_snapshot = _prepare_index(db, vector_store, exclude_id=document_id)
            vector_store.activate_snapshot(new_snapshot)
            activated_snapshot = new_snapshot
            vector_store.load()
            if old_file is not None and old_file.exists() and backup_file is not None:
                shutil.copy2(old_file, backup_file)
                old_file.unlink()
                source_removed = True
            db.delete(record)
            db.commit()
        except Exception as exc:
            db.rollback()
            if activated_snapshot is not None:
                try:
                    vector_store.activate_snapshot(previous_snapshot)
                    if previous_snapshot is not None:
                        vector_store.load()
                except VectorStoreError:
                    logger.exception("Could not restore the previous knowledge index after deletion failure.")
            if source_removed and backup_file is not None and old_file is not None:
                try:
                    os.replace(backup_file, old_file)
                except OSError:
                    logger.exception("Could not restore the original company document after deletion failure.")
            elif backup_file is not None:
                try:
                    backup_file.unlink(missing_ok=True)
                except OSError:
                    logger.warning("A company document rollback copy could not be cleaned up.")
            logger.exception("Company document deletion or reindexing failed.")
            raise DocumentProcessingError(
                "The document could not be deleted. The previous version was preserved."
            ) from exc

        if backup_file is not None:
            try:
                backup_file.unlink(missing_ok=True)
            except OSError:
                logger.warning("A deleted company document rollback copy could not be removed.")
        return True
