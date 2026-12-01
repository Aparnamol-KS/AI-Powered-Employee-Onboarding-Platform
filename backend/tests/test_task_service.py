from datetime import datetime, timezone
from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base
from backend.app.models import Employee, OnboardingPlan, Task
from backend.app.services.task_service import (
    PrerequisiteNotCompletedError,
    TaskNotFoundError,
    complete_employee_task,
    list_employee_tasks,
    recommend_employee_next_task,
)


@pytest.fixture
def db_session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def make_employee(db: Session, email: str) -> Employee:
    employee = Employee(
        name="Test Employee",
        email=email,
        department="Engineering",
        role="Backend Developer",
    )
    db.add(employee)
    db.flush()
    return employee


def make_plan(db: Session, employee: Employee, title: str) -> OnboardingPlan:
    plan = OnboardingPlan(employee=employee, title=title)
    db.add(plan)
    db.flush()
    return plan


def make_task(
    db: Session,
    plan: OnboardingPlan,
    title: str,
    position: int,
    *,
    status: str = "pending",
    prerequisite: Task | None = None,
    completed_at: datetime | None = None,
) -> Task:
    task = Task(
        plan=plan,
        title=title,
        position=position,
        status=status,
        prerequisite=prerequisite,
        completed_at=completed_at,
    )
    db.add(task)
    db.flush()
    return task


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def test_list_employee_tasks_includes_owned_plans_and_excludes_others(
    db_session: Session,
) -> None:
    employee = make_employee(db_session, "first@example.test")
    other_employee = make_employee(db_session, "other@example.test")
    first_plan = make_plan(db_session, employee, "First plan")
    second_plan = make_plan(db_session, employee, "Second plan")
    other_plan = make_plan(db_session, other_employee, "Other plan")
    first_tied_a = make_task(db_session, first_plan, "Tied task A", 1)
    first_tied_b = make_task(db_session, first_plan, "Tied task B", 1)
    first_late = make_task(db_session, first_plan, "Later task", 2)
    first_early = make_task(db_session, first_plan, "Earlier task", 1)
    second_task = make_task(db_session, second_plan, "Second plan task", 1)
    make_task(db_session, other_plan, "Other employee task", 1)
    db_session.commit()

    tasks = list_employee_tasks(db_session, employee.id)

    assert tasks == [first_tied_a, first_tied_b, first_early, first_late, second_task]


def test_recommend_employee_next_task_orders_across_plans(
    db_session: Session,
) -> None:
    other_employee = make_employee(db_session, "other@example.test")
    employee = make_employee(db_session, "first@example.test")
    other_plan = make_plan(db_session, other_employee, "Other plan")
    first_plan = make_plan(db_session, employee, "First plan")
    second_plan = make_plan(db_session, employee, "Second plan")
    make_task(db_session, other_plan, "Other employee", 1)
    earliest_plan_task = make_task(db_session, first_plan, "First plan", 5)
    tied_task = make_task(db_session, first_plan, "Same position", 5)
    make_task(db_session, second_plan, "Lower position, later plan", 1)
    db_session.commit()

    result = recommend_employee_next_task(db_session, employee.id)

    assert result is earliest_plan_task
    assert result is not tied_task


def test_recommend_employee_next_task_returns_none_when_none_is_available(
    db_session: Session,
) -> None:
    employee = make_employee(db_session, "employee@example.test")
    plan = make_plan(db_session, employee, "Plan")
    completed_at = datetime.now(timezone.utc)
    prerequisite = make_task(
        db_session,
        plan,
        "Completed prerequisite",
        1,
        status="completed",
        completed_at=completed_at,
    )
    make_task(
        db_session,
        plan,
        "Completed dependent",
        2,
        status="completed",
        prerequisite=prerequisite,
        completed_at=completed_at,
    )
    db_session.commit()

    assert recommend_employee_next_task(db_session, employee.id) is None


def test_complete_employee_task_completes_owned_task(db_session: Session) -> None:
    employee = make_employee(db_session, "employee@example.test")
    plan = make_plan(db_session, employee, "Plan")
    task = make_task(db_session, plan, "Owned task", 1)
    db_session.commit()

    completed = complete_employee_task(db_session, employee.id, task.id)

    assert completed.status == "completed"
    assert completed.completed_at is not None
    assert as_utc(completed.completed_at).tzinfo == timezone.utc


def test_complete_employee_task_rejects_another_employees_task(
    db_session: Session,
) -> None:
    employee = make_employee(db_session, "employee@example.test")
    other_employee = make_employee(db_session, "other@example.test")
    other_plan = make_plan(db_session, other_employee, "Other plan")
    task = make_task(db_session, other_plan, "Not owned", 1)
    db_session.commit()

    with pytest.raises(TaskNotFoundError):
        complete_employee_task(db_session, employee.id, task.id)

    assert task.status == "pending"


def test_complete_employee_task_rejects_incomplete_prerequisite(
    db_session: Session,
) -> None:
    employee = make_employee(db_session, "employee@example.test")
    plan = make_plan(db_session, employee, "Plan")
    prerequisite = make_task(db_session, plan, "Prerequisite", 1)
    task = make_task(db_session, plan, "Dependent", 2, prerequisite=prerequisite)
    db_session.commit()

    with pytest.raises(PrerequisiteNotCompletedError):
        complete_employee_task(db_session, employee.id, task.id)

    assert task.status == "pending"
    assert task.completed_at is None


def test_completing_an_already_completed_employee_task_is_idempotent(
    db_session: Session,
) -> None:
    employee = make_employee(db_session, "employee@example.test")
    plan = make_plan(db_session, employee, "Plan")
    original_completed_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    task = make_task(
        db_session,
        plan,
        "Already complete",
        1,
        status="completed",
        completed_at=original_completed_at,
    )
    db_session.commit()

    result = complete_employee_task(db_session, employee.id, task.id)

    assert result.status == "completed"
    assert result.completed_at is not None
    assert as_utc(result.completed_at) == original_completed_at
