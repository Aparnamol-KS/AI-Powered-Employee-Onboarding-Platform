from datetime import timezone

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.app.database import Base
from backend.app.models import Employee, OnboardingPlan, Task


@pytest.fixture
def db_session():
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(test_engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=test_engine)

    with Session(test_engine) as session:
        yield session

    test_engine.dispose()


def create_employee(db_session: Session) -> Employee:
    employee = Employee(
        name="Sam Employee",
        email="sam@example.com",
        department="Engineering",
        role="Backend Developer",
    )
    db_session.add(employee)
    db_session.flush()
    return employee


def create_plan(
    db_session: Session,
    employee: Employee,
    title: str,
) -> OnboardingPlan:
    plan = OnboardingPlan(employee=employee, title=title)
    db_session.add(plan)
    db_session.flush()
    return plan


def test_employee_can_have_multiple_plans(db_session: Session) -> None:
    employee = create_employee(db_session)
    first_plan = create_plan(db_session, employee, "First week")
    second_plan = create_plan(db_session, employee, "First month")
    db_session.commit()

    assert employee.onboarding_plans == [first_plan, second_plan]
    assert first_plan.employee is employee
    assert second_plan.employee is employee


def test_plan_tasks_are_ordered_by_position(db_session: Session) -> None:
    employee = create_employee(db_session)
    plan = create_plan(db_session, employee, "First week")
    plan.tasks.extend(
        [
            Task(title="Third task", position=3),
            Task(title="First task", position=1),
            Task(title="Second task", position=2),
        ]
    )
    db_session.commit()

    assert [task.position for task in plan.tasks] == [1, 2, 3]
    assert [task.title for task in plan.tasks] == [
        "First task",
        "Second task",
        "Third task",
    ]


@pytest.mark.parametrize("status", ["pending", "completed"])
def test_task_accepts_allowed_statuses(db_session: Session, status: str) -> None:
    employee = create_employee(db_session)
    plan = create_plan(db_session, employee, "First week")
    task = Task(plan=plan, title="Set up Python", position=1, status=status)
    db_session.add(task)

    db_session.commit()

    assert task.status == status


def test_task_rejects_invalid_status(db_session: Session) -> None:
    employee = create_employee(db_session)
    plan = create_plan(db_session, employee, "First week")
    db_session.add(Task(plan=plan, title="Set up Python", position=1, status="blocked"))

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_task_dependency_relationships(db_session: Session) -> None:
    employee = create_employee(db_session)
    plan = create_plan(db_session, employee, "First week")
    prerequisite = Task(plan=plan, title="Install Python", position=1)
    db_session.add(prerequisite)
    db_session.flush()

    dependent = Task(
        plan=plan,
        title="Install project tools",
        position=2,
        prerequisite=prerequisite,
    )
    db_session.add(dependent)
    db_session.commit()

    assert dependent.prerequisite is prerequisite
    assert prerequisite.dependents == [dependent]


def test_task_rejects_self_dependency(db_session: Session) -> None:
    employee = create_employee(db_session)
    plan = create_plan(db_session, employee, "First week")
    task = Task(plan=plan, title="Set up Python", position=1)
    db_session.add(task)
    db_session.flush()
    task.depends_on_task_id = task.id

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_task_rejects_dependency_from_another_plan(db_session: Session) -> None:
    employee = create_employee(db_session)
    first_plan = create_plan(db_session, employee, "First week")
    second_plan = create_plan(db_session, employee, "First month")
    prerequisite = Task(plan=first_plan, title="Install Python", position=1)
    dependent = Task(plan=second_plan, title="Install project tools", position=1)
    db_session.add_all([prerequisite, dependent])
    db_session.flush()
    dependent.prerequisite = prerequisite
    assert dependent.plan_id == second_plan.id

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_plan_created_at_default_is_utc() -> None:
    created_at_default = OnboardingPlan.__table__.columns["created_at"].default.arg(
        None
    )

    assert created_at_default.tzinfo is timezone.utc
