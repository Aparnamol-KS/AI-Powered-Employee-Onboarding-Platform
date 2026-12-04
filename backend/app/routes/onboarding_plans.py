from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.app.database import get_db
from backend.app.dependencies.auth import (
    get_current_user,
    require_admin,
    require_trusted_origin,
)
from backend.app.models import Employee, ManagerAssignment, OnboardingPlan, Task, User
from backend.app.schemas.onboarding_plan import (
    OnboardingPlanCreate,
    OnboardingPlanDetailResponse,
    OnboardingPlanResponse,
)
from backend.app.services.onboarding_template_service import get_active_template

router = APIRouter(tags=["onboarding plans"])


def _user_can_access_employee(db: Session, employee_id: int, user: User) -> bool:
    if user.role == "admin":
        return True
    if user.role == "employee":
        return user.employee_id is not None and user.employee_id == employee_id
    if user.role == "manager":
        assignment_id = db.scalar(
            select(ManagerAssignment.id).where(
                ManagerAssignment.manager_user_id == user.id,
                ManagerAssignment.employee_id == employee_id,
            )
        )
        return assignment_id is not None
    return False


@router.post(
    "/employees/{employee_id}/plans",
    response_model=OnboardingPlanResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_onboarding_plan(
    employee_id: int,
    plan_data: OnboardingPlanCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> OnboardingPlan:
    del admin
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
    current_user: User = Depends(get_current_user),
) -> list[OnboardingPlan]:
    if (
        db.get(Employee, employee_id) is None
        or not _user_can_access_employee(db, employee_id, current_user)
    ):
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
    current_user: User = Depends(get_current_user),
) -> OnboardingPlan:
    plan = db.get(OnboardingPlan, plan_id)
    if plan is None or not _user_can_access_employee(
        db,
        plan.employee_id,
        current_user,
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding plan not found.",
        )

    statement = (
        select(OnboardingPlan)
        .options(selectinload(OnboardingPlan.tasks))
        .where(OnboardingPlan.id == plan_id)
    )
    loaded_plan = db.scalar(statement)
    if loaded_plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding plan not found.",
        )
    return loaded_plan


@router.post(
    "/employees/{employee_id}/plans/generate",
    response_model=OnboardingPlanDetailResponse,
    status_code=status.HTTP_201_CREATED,
    
)
def generate_onboarding_plan(
    employee_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    _: None = Depends(require_trusted_origin),
) -> OnboardingPlan:
    del admin
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found.",
        )

    if employee.template_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Select an active onboarding template for this employee before generating a plan.",
        )

    template = get_active_template(db, employee.template_id)
    if template is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The employee's selected onboarding template is unavailable. Select an active template before generating a plan.",
        )

    existing_plan = db.scalar(
        select(OnboardingPlan.id).where(
            OnboardingPlan.employee_id == employee.id,
            OnboardingPlan.template_id == template.id,
        )
    )
    if existing_plan is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This onboarding template has already been assigned to the employee.",
        )

    plan = OnboardingPlan(
        employee_id=employee.id,
        template_id=template.id,
        title=template.name,
    )
    task_ids: dict[int, int] = {}

    try:
        db.add(plan)
        db.flush()

        for template_task in template.tasks:
            task = Task(
                plan_id=plan.id,
                title=template_task.title,
                description=template_task.description,
                position=template_task.position,
                depends_on_task_id=(
                    task_ids[template_task.depends_on_task_id]
                    if template_task.depends_on_task_id is not None
                    else None
                ),
            )
            db.add(task)
            db.flush()
            task_ids[template_task.id] = task.id

        db.commit()
    except IntegrityError as exc:
        db.rollback()
        duplicate = db.scalar(
            select(OnboardingPlan.id).where(
                OnboardingPlan.employee_id == employee.id,
                OnboardingPlan.template_id == template.id,
            )
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This onboarding template has already been assigned to the employee.",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create onboarding plan.",
        ) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create onboarding plan.",
        ) from exc

    statement = (
        select(OnboardingPlan)
        .options(selectinload(OnboardingPlan.tasks))
        .where(OnboardingPlan.id == plan.id)
    )
    return db.scalar(statement)
