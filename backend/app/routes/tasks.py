from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.dependencies.auth import get_current_user, require_admin, require_trusted_origin
from backend.app.models import ManagerAssignment, OnboardingPlan, Task, User
from backend.app.schemas.task import NextTaskResponse, TaskCreate, TaskResponse
from backend.app.services.task_service import (
    OnboardingPlanNotFoundError,
    PrerequisiteNotCompletedError,
    TaskNotFoundError,
)
from backend.app.services.task_service import (
    complete_employee_task as complete_employee_task_record,
)
from backend.app.services.task_service import (
    create_task as create_task_record,
)
from backend.app.services.task_service import (
    get_task as get_task_record,
)
from backend.app.services.task_service import (
    list_plan_tasks as list_plan_task_records,
)
from backend.app.services.task_service import (
    recommend_next_task as recommend_next_task_record,
)

router = APIRouter(tags=["tasks"])


def _user_can_access_plan(db: Session, plan: OnboardingPlan, user: User) -> bool:
    if user.role == "admin":
        return True
    if user.role == "employee":
        return user.employee_id is not None and user.employee_id == plan.employee_id
    if user.role == "manager":
        assignment_id = db.scalar(
            select(ManagerAssignment.id).where(
                ManagerAssignment.manager_user_id == user.id,
                ManagerAssignment.employee_id == plan.employee_id,
            )
        )
        return assignment_id is not None
    return False


def _get_accessible_plan_or_404(
    db: Session,
    plan_id: int,
    user: User,
) -> OnboardingPlan:
    plan = db.get(OnboardingPlan, plan_id)
    if plan is None or not _user_can_access_plan(db, plan, user):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding plan not found.",
        )
    return plan


@router.post(
    "/plans/{plan_id}/tasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_task(
    plan_id: int,
    task_data: TaskCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> Task:
    del admin
    try:
        return create_task_record(
            db,
            plan_id,
            title=task_data.title,
            description=task_data.description,
            position=task_data.position,
        )
    except OnboardingPlanNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding plan not found.",
        ) from None


@router.get("/plans/{plan_id}/tasks", response_model=list[TaskResponse])
def list_plan_tasks(
    plan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Task]:
    _get_accessible_plan_or_404(db, plan_id, current_user)
    try:
        return list_plan_task_records(db, plan_id)
    except OnboardingPlanNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding plan not found.",
        ) from None


@router.get("/tasks/{task_id}", response_model=TaskResponse)
def get_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Task:
    try:
        task = get_task_record(db, task_id)
    except TaskNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found.",
        ) from None
    plan = db.get(OnboardingPlan, task.plan_id)
    if plan is None or not _user_can_access_plan(db, plan, current_user):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found.",
        )
    return task


@router.post("/tasks/{task_id}/complete", response_model=TaskResponse)
def complete_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
    _: None = Depends(require_trusted_origin),
) -> Task:
    if current_user.role != "employee" or current_user.employee_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to complete this task.",
        )

    try:
        return complete_employee_task_record(
            db,
            current_user.employee_id,
            task_id,
        )
    except TaskNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found.",
        ) from None
    except PrerequisiteNotCompletedError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Task cannot be completed until its prerequisite is completed.",
        ) from None


@router.get("/plans/{plan_id}/tasks/next", response_model=NextTaskResponse)
def recommend_next_task(
    plan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> NextTaskResponse:
    _get_accessible_plan_or_404(db, plan_id, current_user)
    try:
        task = recommend_next_task_record(db, plan_id)
    except OnboardingPlanNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding plan not found.",
        ) from None
    return NextTaskResponse(task=task)
