from typing import Literal

from pydantic import BaseModel, Field, field_validator

MAX_QUESTION_LENGTH = 1000


class KnowledgeAskRequest(BaseModel):
    question: str = Field(max_length=MAX_QUESTION_LENGTH)

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        question = value.strip()
        if not question:
            raise ValueError("question must not be empty or whitespace-only")
        return question


class KnowledgeSourceResponse(BaseModel):
    document_name: str
    page_number: int | None
    chunk_index: int


class KnowledgeAnswerResponse(BaseModel):
    answer: str
    status: Literal["answered", "insufficient_context"]
    sources: list[KnowledgeSourceResponse]
