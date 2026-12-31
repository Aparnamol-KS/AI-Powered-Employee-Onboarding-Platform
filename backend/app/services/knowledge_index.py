import threading

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.company_document import KnowledgeIndexGeneration
from backend.app.services.vector_store import VectorStore, VectorStoreError


class KnowledgeIndexUnavailable(VectorStoreError):
    """The committed knowledge snapshot could not be loaded."""


# SQLite is used by the local tests. PostgreSQL also coordinates readers and
# publishers in different processes through the committed generation row.
snapshot_load_lock = threading.RLock()


def load_published_store(db: Session, vector_store: VectorStore) -> VectorStore:
    statement = select(KnowledgeIndexGeneration.snapshot_name).where(
        KnowledgeIndexGeneration.id == 1
    )

    def load(snapshot_name: str | None) -> VectorStore:
        if snapshot_name is None:
            raise KnowledgeIndexUnavailable("No knowledge generation has been published.")
        try:
            return vector_store.open_snapshot(snapshot_name)
        except VectorStoreError as exc:
            raise KnowledgeIndexUnavailable("The knowledge index is unavailable.") from exc

    bind = db.get_bind()
    if bind.dialect.name == "postgresql":
        # Keep the shared row lock only while loading the immutable files. A
        # publisher waits for these loads before retiring the old generation.
        connection = db.connection()
        savepoint = connection.begin_nested()
        try:
            return load(connection.scalar(statement.with_for_update(read=True)))
        finally:
            savepoint.rollback()
    with snapshot_load_lock:
        return load(db.scalar(statement))
