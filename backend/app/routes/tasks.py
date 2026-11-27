from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models import OnboardingPlan, Task
from backend.app.schemas.task import NextTaskResponse, TaskCreate, TaskResponse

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
    if db.get(OnboardingPlan, plan_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding plan not found.",
        )

    task = Task(
        plan_id=plan_id,
        title=task_data.title,
        description=task_data.description,
        position=task_data.position,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@router.get("/plans/{plan_id}/tasks", response_model=list[TaskResponse])
def list_plan_tasks(plan_id: int, db: Session = Depends(get_db)) -> list[Task]:
    if db.get(OnboardingPlan, plan_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding plan not found.",
        )

    statement = (
        select(Task)
        .where(Task.plan_id == plan_id)
        .order_by(Task.position, Task.id)
    )
    return list(db.scalars(statement).all())


@router.get("/tasks/{task_id}", response_model=TaskResponse)
def get_task(task_id: int, db: Session = Depends(get_db)) -> Task:
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found.",
        )

    return task


@router.post("/tasks/{task_id}/complete", response_model=TaskResponse)
def complete_task(task_id: int, db: Session = Depends(get_db)) -> Task:
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found.",
        )

    if task.status == "completed":
        return task

    if task.prerequisite is not None and task.prerequisite.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Task cannot be completed until its prerequisite is completed.",
        )

    task.status = "completed"
    task.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    return task


@router.get("/plans/{plan_id}/tasks/next", response_model=NextTaskResponse)
def recommend_next_task(
    plan_id: int,
    db: Session = Depends(get_db),
) -> NextTaskResponse:
    if db.get(OnboardingPlan, plan_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding plan not found.",
        )

    statement = (
        select(Task)
        .where(
            Task.plan_id == plan_id,
            Task.status == "pending",
            or_(
                Task.depends_on_task_id.is_(None),
                Task.prerequisite.has(Task.status == "completed"),
            ),
        )
        .order_by(Task.position, Task.id)
        .limit(1)
    )
    return NextTaskResponse(task=db.scalar(statement))
