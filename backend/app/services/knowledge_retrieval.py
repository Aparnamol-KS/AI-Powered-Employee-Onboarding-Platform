from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import CompanyDocument
from backend.app.services.document_loader import (
    DEFAULT_DOCUMENTS_ROOT,
    discover_documents,
)
from backend.app.services.document_management import DOCUMENT_UPLOAD_ROOT
from backend.app.services.knowledge_index import load_published_store
from backend.app.services.vector_store import SearchResult, VectorStore

TOP_K = 3
# BGE-small on the bundled V2 corpus: 0.60 kept all 31 expected sources
# that ranked in the top three and rejected all six off-topic probes.
MIN_RELEVANCE_SCORE = 0.60
ROLE_VISIBILITIES = {
    "employee": ("company",),
    "manager": ("company", "management"),
    "admin": ("company", "management", "admin"),
}


def allowed_knowledge_paths(db: Session, role: str) -> set[str]:
    visibilities = ROLE_VISIBILITIES.get(role)
    if not visibilities:
        return set()

    # Bundled sources are relative to the built-in root. Managed sources use
    # the reserved upload directory and the immutable key of the live version.
    root = DEFAULT_DOCUMENTS_ROOT.resolve()
    upload_directory = DOCUMENT_UPLOAD_ROOT.name
    allowed_paths = {
        path.relative_to(root).as_posix()
        for path in discover_documents(root)
        if path.relative_to(root).parts[0].casefold() != upload_directory.casefold()
    }
    file_keys = db.scalars(
        select(CompanyDocument.file_key).where(
            CompanyDocument.status == "completed",
            CompanyDocument.visibility.in_(visibilities),
            CompanyDocument.file_key.is_not(None),
        )
    )
    allowed_paths.update(f"{upload_directory}/{key}" for key in file_keys)

    return allowed_paths


def search_company_knowledge(
    db: Session, role: str, vector_store: VectorStore, question: str
) -> list[SearchResult]:
    if role not in ROLE_VISIBILITIES:
        return []
    published_store = load_published_store(db, vector_store)
    allowed_paths = allowed_knowledge_paths(db, role)
    results = published_store.search(
        question, top_k=TOP_K, allowed_source_paths=allowed_paths
    )
    return [
        result
        for result in results
        if result.chunk.source_path in allowed_paths
        and result.score >= MIN_RELEVANCE_SCORE
    ]
