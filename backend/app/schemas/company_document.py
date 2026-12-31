from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


DocumentVisibility = Literal["company", "management", "admin"]
DocumentProcessingStatus = Literal["processing", "completed", "failed"]


class CompanyDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_name: str
    media_type: str
    file_size: int | None
    status: DocumentProcessingStatus
    visibility: DocumentVisibility | None
    last_error: str | None
    uploaded_at: datetime
    updated_at: datetime
