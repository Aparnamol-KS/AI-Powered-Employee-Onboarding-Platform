import logging
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.dependencies.auth import require_admin, require_trusted_origin
from backend.app.models import Employee, User
from backend.app.routes.knowledge import get_vector_store
from backend.app.schemas.ai_plan_draft import (
    ApproveAIPlanDraftRequest,
    OnboardingPlanDraftResponse,
)
from backend.app.schemas.onboarding_plan import OnboardingPlanDetailResponse
from backend.app.services.ai_plan_approval import (
    PlanApprovalConflictError,
    PlanApprovalPersistenceError,
    approve_ai_plan_draft as approve_ai_plan_draft_record,
)
from backend.app.services.ai_plan_generation import (
    AIPlanGenerationService,
    PlanDraftGenerationError,
    PlanDraftRetrievalError,
)
from backend.app.services.knowledge_index import KnowledgeIndexUnavailable, load_published_store
from backend.app.services.knowledge_retrieval import allowed_knowledge_paths

logger = logging.getLogger(__name__)
router = APIRouter(tags=["AI onboarding plan drafts"])


@lru_cache(maxsize=1)
def get_ai_plan_generation_service() -> AIPlanGenerationService:
    return AIPlanGenerationService()


@router.post(
    "/employees/{employee_id}/plans/ai-draft",
    response_model=OnboardingPlanDraftResponse,
    dependencies=[Depends(require_trusted_origin)],
)
def generate_ai_plan_draft(
    employee_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    generation_service: AIPlanGenerationService = Depends(
        get_ai_plan_generation_service
    ),
) -> OnboardingPlanDraftResponse:
    del admin
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found.",
        )

    try:
        vector_store = load_published_store(db, get_vector_store())
        return generation_service.generate_draft(
            employee, vector_store, allowed_source_paths=allowed_knowledge_paths(db, "employee")
        )
    except (KnowledgeIndexUnavailable, PlanDraftRetrievalError) as exc:
        logger.error(
            "AI onboarding plan context retrieval failed (%s).",
            type(exc.__cause__ or exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Company onboarding context is unavailable.",
        ) from exc
    except PlanDraftGenerationError as exc:
        logger.error(
            "AI onboarding plan draft generation failed (%s).",
            type(exc.__cause__ or exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not generate a valid onboarding plan draft.",
        ) from exc


@router.post(
    "/employees/{employee_id}/plans/ai-draft/approve",
    response_model=OnboardingPlanDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_trusted_origin)],
)
def approve_ai_plan_draft(
    employee_id: int,
    request: ApproveAIPlanDraftRequest,
    response: Response,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> OnboardingPlanDetailResponse:
    del admin
    if db.get(Employee, employee_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found.",
        )

    try:
        plan, created = approve_ai_plan_draft_record(
            db,
            employee_id,
            request.approval_id,
            request,
        )
    except PlanApprovalConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This approval ID was already used for different plan content.",
        ) from exc
    except PlanApprovalPersistenceError as exc:
        logger.error(
            "AI onboarding plan approval failed (%s).",
            type(exc.__cause__ or exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save the approved onboarding plan.",
        ) from exc

    if not created:
        response.status_code = status.HTTP_200_OK
    return plan
