import logging
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.dependencies.auth import get_current_user
from backend.app.models import User

from backend.app.schemas.knowledge import (
    KnowledgeAnswerResponse,
    KnowledgeAskRequest,
)
from backend.app.services.answer_generation import (
    AnswerGenerationError,
    AnswerGenerationService,
    MissingGroqAPIKeyError,
)
from backend.app.services.vector_store import VectorStore, VectorStoreError

TOP_K = 3
KNOWLEDGE_ROLES = frozenset({"employee", "manager", "admin"})
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


def require_knowledge_access(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role not in KNOWLEDGE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to access company knowledge.",
        )
    return current_user


@lru_cache(maxsize=1)
def get_vector_store() -> VectorStore:
    vector_store = VectorStore()
    try:
        vector_store.load()
    except VectorStoreError as exc:
        raise HTTPException(
            status_code=503,
            detail="The knowledge index is unavailable.",
        ) from exc
    return vector_store


@lru_cache(maxsize=1)
def get_answer_generation_service() -> AnswerGenerationService:
    return AnswerGenerationService()


@router.post(
    "/ask",
    response_model=KnowledgeAnswerResponse,
)
def ask_knowledge(
    request: KnowledgeAskRequest,
    current_user: User = Depends(require_knowledge_access),
    vector_store: VectorStore = Depends(get_vector_store),
    answer_service: AnswerGenerationService = Depends(get_answer_generation_service),
) -> KnowledgeAnswerResponse:
    del current_user
    try:
        search_results = vector_store.search(request.question, top_k=TOP_K)
    except Exception as exc:
        logger.exception("Knowledge retrieval failed.")
        raise HTTPException(
            status_code=503,
            detail="Knowledge retrieval is unavailable.",
        ) from exc

    try:
        generated = answer_service.generate_answer(request.question, search_results)
    except MissingGroqAPIKeyError as exc:
        logger.error(
            "Answer generation is unavailable because GROQ_API_KEY is not configured."
        )
        raise HTTPException(
            status_code=503,
            detail="Answer generation is not configured.",
        ) from exc
    except AnswerGenerationError as exc:
        logger.exception("Knowledge answer generation failed.")
        raise HTTPException(
            status_code=502,
            detail="Answer generation failed.",
        ) from exc
    except Exception as exc:
        logger.exception(
            "Unexpected Knowledge Assistant failure during answer generation."
        )
        raise HTTPException(
            status_code=500,
            detail="The knowledge assistant request failed.",
        ) from exc

    return KnowledgeAnswerResponse(
        answer=generated.answer,
        status=generated.status,
        sources=[
            {
                "document_name": source.document_name,
                "page_number": source.page_number,
                "chunk_index": source.chunk_index,
            }
            for source in generated.sources
        ],
    )
