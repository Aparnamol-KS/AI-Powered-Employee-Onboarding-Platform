from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.database import get_db
from backend.app.models import Employee, OnboardingPlan
from backend.app.schemas.onboarding_plan import (
    OnboardingPlanCreate,
    OnboardingPlanDetailResponse,
    OnboardingPlanResponse,
)

router = APIRouter(tags=["onboarding plans"])


@router.post(
    "/employees/{employee_id}/plans",
    response_model=OnboardingPlanResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_onboarding_plan(
    employee_id: int,
    plan_data: OnboardingPlanCreate,
    db: Session = Depends(get_db),
) -> OnboardingPlan:
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found.",
        )

    plan = OnboardingPlan(employee_id=employee_id, title=plan_data.title)
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return plan


@router.get(
    "/employees/{employee_id}/plans",
    response_model=list[OnboardingPlanResponse],
)
def list_employee_plans(
    employee_id: int,
    db: Session = Depends(get_db),
) -> list[OnboardingPlan]:
    if db.get(Employee, employee_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found.",
        )

    statement = (
        select(OnboardingPlan)
        .where(OnboardingPlan.employee_id == employee_id)
        .order_by(OnboardingPlan.id)
    )
    return list(db.scalars(statement).all())


@router.get("/plans/{plan_id}", response_model=OnboardingPlanDetailResponse)
def get_onboarding_plan(
    plan_id: int,
    db: Session = Depends(get_db),
) -> OnboardingPlan:
    statement = (
        select(OnboardingPlan)
        .options(selectinload(OnboardingPlan.tasks))
        .where(OnboardingPlan.id == plan_id)
    )
    plan = db.scalar(statement)
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding plan not found.",
        )

    return plan
