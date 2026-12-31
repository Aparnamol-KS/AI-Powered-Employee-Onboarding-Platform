import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.dependencies.auth import require_admin, require_trusted_origin
from backend.app.models import CompanyDocument, User
from backend.app.routes.knowledge import get_vector_store
from backend.app.schemas.company_document import CompanyDocumentResponse, DocumentVisibility
from backend.app.services.document_management import (
    DOCUMENT_SIZE_LIMIT,
    DocumentManagementError,
    DocumentProcessingError,
    delete_company_document,
    get_company_document,
    list_company_documents,
    rebuild_company_index,
    upload_company_document,
)
from backend.app.services.vector_store import VectorStore

logger = logging.getLogger(__name__)
MAX_MULTIPART_BYTES = DOCUMENT_SIZE_LIMIT + 64 * 1024


class DocumentUploadRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request: Request):
            if request.method != "POST":
                return await handler(request)

            try:
                declared_size = int(request.headers.get("content-length", "0"))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="Invalid Content-Length.") from exc
            if declared_size > MAX_MULTIPART_BYTES:
                raise HTTPException(status_code=413, detail="Document upload is too large.")

            received = 0

            async def receive():
                nonlocal received
                message = await request.receive()
                received += len(message.get("body", b""))
                if received > MAX_MULTIPART_BYTES:
                    raise HTTPException(status_code=413, detail="Document upload is too large.")
                return message

            return await handler(Request(request.scope, receive=receive))

        return handle


router = APIRouter(
    prefix="/admin/documents", tags=["company documents"], route_class=DocumentUploadRoute
)


def _read_upload(file: UploadFile) -> bytes:
    if file.size is not None and file.size > DOCUMENT_SIZE_LIMIT:
        raise HTTPException(status_code=413, detail="The document exceeds the 10 MiB size limit.")
    content = bytearray()
    while True:
        part = file.file.read(min(1024 * 1024, DOCUMENT_SIZE_LIMIT + 1 - len(content)))
        if not part:
            break
        content.extend(part)
        if len(content) > DOCUMENT_SIZE_LIMIT:
            raise HTTPException(status_code=413, detail="The document exceeds the 10 MiB size limit.")
    return bytes(content)


@router.get("", response_model=list[CompanyDocumentResponse])
def list_documents(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[CompanyDocument]:
    del admin
    return list_company_documents(db)


@router.post(
    "",
    response_model=CompanyDocumentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_trusted_origin)],
)
def upload_document(
    file: UploadFile = File(...),
    visibility: DocumentVisibility | None = Form(default=None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    vector_store: VectorStore = Depends(get_vector_store),
) -> CompanyDocumentResponse:
    del admin
    try:
        content = _read_upload(file)
        record = upload_company_document(
            db,
            vector_store,
            filename=file.filename or "",
            media_type=file.content_type,
            content=content,
            visibility=visibility,
        )
        return CompanyDocumentResponse.model_validate(record)
    except DocumentManagementError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DocumentProcessingError as exc:
        logger.exception("Company document processing failed.")
        raise HTTPException(
            status_code=503,
            detail="Could not confirm the document update. Refresh the document list before retrying.",
        ) from exc
    finally:
        file.file.close()


@router.post(
    "/rebuild",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_trusted_origin)],
)
def rebuild_index(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    vector_store: VectorStore = Depends(get_vector_store),
) -> None:
    del admin
    try:
        rebuild_company_index(db, vector_store)
    except DocumentProcessingError as exc:
        raise HTTPException(status_code=503, detail="Could not rebuild the knowledge index.") from exc


@router.get("/{document_id}", response_model=CompanyDocumentResponse)
def get_document_status(
    document_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CompanyDocument:
    del admin
    document = get_company_document(db, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return document


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_trusted_origin)],
)
def delete_document(
    document_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    vector_store: VectorStore = Depends(get_vector_store),
) -> None:
    del admin
    try:
        if not delete_company_document(db, vector_store, document_id):
            raise HTTPException(status_code=404, detail="Document not found.")
    except DocumentProcessingError as exc:
        logger.exception("Company document deletion failed.")
        raise HTTPException(
            status_code=503,
            detail="The document could not be removed from the knowledge index.",
        ) from exc
