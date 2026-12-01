from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models import Task
from backend.app.schemas.task import NextTaskResponse, TaskCreate, TaskResponse
from backend.app.services.task_service import (
    OnboardingPlanNotFoundError,
    PrerequisiteNotCompletedError,
    TaskNotFoundError,
    complete_task as complete_task_record,
    create_task as create_task_record,
    get_task as get_task_record,
    list_plan_tasks as list_plan_task_records,
    recommend_next_task as recommend_next_task_record,
)

router = APIRouter(tags=["tasks"])


@router.post(
    "/plans/{plan_id}/tasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_task(
    plan_id: int,
    task_data: TaskCreate,
    db: Session = Depends(get_db),
) -> Task:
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
def list_plan_tasks(plan_id: int, db: Session = Depends(get_db)) -> list[Task]:
    try:
        return list_plan_task_records(db, plan_id)
    except OnboardingPlanNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding plan not found.",
        ) from None


@router.get("/tasks/{task_id}", response_model=TaskResponse)
def get_task(task_id: int, db: Session = Depends(get_db)) -> Task:
    try:
        return get_task_record(db, task_id)
    except TaskNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found.",
        ) from None


@router.post("/tasks/{task_id}/complete", response_model=TaskResponse)
def complete_task(task_id: int, db: Session = Depends(get_db)) -> Task:
    try:
        return complete_task_record(db, task_id)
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
) -> NextTaskResponse:
    try:
        task = recommend_next_task_record(db, plan_id)
    except OnboardingPlanNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding plan not found.",
        ) from None
    return NextTaskResponse(task=task)
