from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.dependencies.auth import require_admin
from backend.app.models import OnboardingTemplate, User
from backend.app.schemas.onboarding_template import (
    OnboardingTemplateDetail,
    OnboardingTemplateSummary,
)
from backend.app.services.onboarding_template_service import (
    get_active_template,
    list_active_templates,
)

router = APIRouter(prefix="/onboarding-templates", tags=["onboarding templates"])


@router.get("", response_model=list[OnboardingTemplateSummary])
def list_templates(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> list[OnboardingTemplate]:
    del admin
    return list_active_templates(db)


@router.get("/{template_id}", response_model=OnboardingTemplateDetail)
def get_template(
    template_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> OnboardingTemplate:
    del admin
    template = get_active_template(db, template_id)
    if template is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding template not found.",
        )
    return template
