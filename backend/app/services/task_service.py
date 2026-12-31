from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.app.models import OnboardingPlan, Task


class OnboardingPlanNotFoundError(Exception):
    """Raised when a task operation references a missing plan."""


class TaskNotFoundError(Exception):
    """Raised when a task operation references a missing task."""


class PrerequisiteNotCompletedError(Exception):
    """Raised when a task prerequisite prevents completion."""


def create_task(
    db: Session,
    plan_id: int,
    *,
    title: str,
    description: str | None,
    position: int,
) -> Task:
    if db.get(OnboardingPlan, plan_id) is None:
        raise OnboardingPlanNotFoundError

    task = Task(
        plan_id=plan_id,
        title=title,
        description=description,
        position=position,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def list_plan_tasks(db: Session, plan_id: int) -> list[Task]:
    if db.get(OnboardingPlan, plan_id) is None:
        raise OnboardingPlanNotFoundError

    statement = (
        select(Task)
        .where(Task.plan_id == plan_id)
        .order_by(Task.position, Task.id)
    )
    return list(db.scalars(statement).all())


def get_task(db: Session, task_id: int) -> Task:
    task = db.get(Task, task_id)
    if task is None:
        raise TaskNotFoundError
    return task


def complete_task(db: Session, task_id: int) -> Task:
    task = get_task(db, task_id)
    return _complete_task_record(db, task)


def _complete_task_record(db: Session, task: Task) -> Task:
    if task.status == "completed":
        return task

    if task.prerequisite is not None and task.prerequisite.status != "completed":
        raise PrerequisiteNotCompletedError

    task.status = "completed"
    task.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    return task


def recommend_next_task(db: Session, plan_id: int) -> Task | None:
    if db.get(OnboardingPlan, plan_id) is None:
        raise OnboardingPlanNotFoundError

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
    return db.scalar(statement)


def list_employee_tasks(
    db: Session, employee_id: int, *, limit: int | None = None
) -> list[Task]:
    statement = (
        select(Task)
        .join(OnboardingPlan, Task.plan_id == OnboardingPlan.id)
        .where(OnboardingPlan.employee_id == employee_id)
        .order_by(OnboardingPlan.id, Task.position, Task.id)
    )
    return list(db.scalars(statement.limit(limit)).all())


def recommend_employee_next_task(db: Session, employee_id: int) -> Task | None:
    statement = (
        select(Task)
        .join(OnboardingPlan, Task.plan_id == OnboardingPlan.id)
        .where(
            OnboardingPlan.employee_id == employee_id,
            Task.status == "pending",
            or_(
                Task.depends_on_task_id.is_(None),
                Task.prerequisite.has(Task.status == "completed"),
            ),
        )
        .order_by(OnboardingPlan.id, Task.position, Task.id)
        .limit(1)
    )
    return db.scalar(statement)


def complete_employee_task(db: Session, employee_id: int, task_id: int) -> Task:
    statement = (
        select(Task)
        .join(OnboardingPlan, Task.plan_id == OnboardingPlan.id)
        .where(
            Task.id == task_id,
            OnboardingPlan.employee_id == employee_id,
        )
    )
    task = db.scalar(statement)
    if task is None:
        raise TaskNotFoundError

    return _complete_task_record(db, task)
