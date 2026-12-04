from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


DocumentProcessingStatus = Literal["processing", "completed", "failed"]


class CompanyDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_name: str
    media_type: str
    file_size: int | None
    status: DocumentProcessingStatus
    last_error: str | None
    uploaded_at: datetime
    updated_at: datetime
