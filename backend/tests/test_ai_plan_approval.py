from collections.abc import Iterator
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.dependencies.auth import get_current_user
from backend.app.main import app
from backend.app.models import Employee, OnboardingPlan, Task
from backend.app.schemas.ai_plan_draft import OnboardingPlanDraft
from backend.app.services import ai_plan_approval
from backend.app.services.ai_plan_approval import (
    PlanApprovalConflictError,
    PlanApprovalPersistenceError,
    approve_ai_plan_draft,
    fingerprint_plan_content,
)

TRUSTED_ORIGIN = "http://testserver"


@pytest.fixture
def approval_api_context(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, sessionmaker[Session]]]:
    monkeypatch.setenv("TRUSTED_FRONTEND_ORIGINS", TRUSTED_ORIGIN)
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
    test_session_factory = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
    )
    previous_overrides = app.dependency_overrides.copy()

    def override_get_db() -> Iterator[Session]:
        db = test_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=20,
        role="admin",
        employee_id=None,
    )
    try:
        with TestClient(app) as client:
            yield client, test_session_factory
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        test_engine.dispose()


def create_employee(session_factory: sessionmaker[Session], email: str) -> int:
    with session_factory.begin() as db:
        employee = Employee(
            name="Approval Employee",
            email=email,
            department="Engineering",
            role="Backend Developer",
            experience_level="1-3 years",
        )
        db.add(employee)
        db.flush()
        return employee.id


def make_draft() -> OnboardingPlanDraft:
    return OnboardingPlanDraft.model_validate(
        {
            "title": "Backend onboarding plan",
            "tasks": [
                {
                    "key": "review_guide",
                    "title": "Review the development guide",
                    "description": "Read the current development setup guide.",
                    "position": 1,
                    "depends_on": None,
                },
                {
                    "key": "configure_tools",
                    "title": "Configure development tools",
                    "description": "Install and configure the required local tools.",
                    "position": 2,
                    "depends_on": "review_guide",
                },
            ],
        }
    )


def request_payload(approval_id: UUID, draft: OnboardingPlanDraft | None = None) -> dict:
    plan_draft = draft or make_draft()
    return {
        "approval_id": str(approval_id),
        "title": plan_draft.title,
        "tasks": [task.model_dump() for task in plan_draft.tasks],
    }


def approve_request(
    client: TestClient,
    employee_id: int,
    payload: dict,
) -> object:
    return client.post(
        f"/employees/{employee_id}/plans/ai-draft/approve",
        headers={"Origin": TRUSTED_ORIGIN},
        json=payload,
    )


def test_successful_approval_persists_null_template_and_task_dependencies(
    approval_api_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = approval_api_context
    employee_id = create_employee(session_factory, "approval@example.test")

    response = approve_request(client, employee_id, request_payload(uuid4()))

    assert response.status_code == 201
    plan = response.json()
    assert plan["employee_id"] == employee_id
    assert plan["template_id"] is None
    assert len(plan["tasks"]) == 2
    assert plan["tasks"][0]["depends_on_task_id"] is None
    assert plan["tasks"][1]["depends_on_task_id"] == plan["tasks"][0]["id"]
    with session_factory() as db:
        saved_plan = db.get(OnboardingPlan, plan["id"])
        assert saved_plan is not None
        assert saved_plan.template_id is None
        assert saved_plan.approval_fingerprint == fingerprint_plan_content(
            employee_id,
            make_draft(),
        )
        assert db.scalar(select(func.count()).select_from(Task)) == 2


def test_retry_with_same_approval_id_returns_existing_plan(
    approval_api_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = approval_api_context
    employee_id = create_employee(session_factory, "retry@example.test")
    payload = request_payload(uuid4())

    created = approve_request(client, employee_id, payload)
    retried = approve_request(client, employee_id, payload)

    assert created.status_code == 201
    assert retried.status_code == 200
    assert retried.json()["id"] == created.json()["id"]
    with session_factory() as db:
        assert db.scalar(select(func.count()).select_from(OnboardingPlan)) == 1
        assert db.scalar(select(func.count()).select_from(Task)) == 2


def test_reusing_approval_id_with_changed_content_returns_409(
    approval_api_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = approval_api_context
    employee_id = create_employee(approval_api_context[1], "changed@example.test")
    approval_id = uuid4()
    first = approve_request(client, employee_id, request_payload(approval_id))
    changed_draft = make_draft().model_copy(update={"title": "Changed plan title"})

    changed = approve_request(
        client,
        employee_id,
        request_payload(approval_id, changed_draft),
    )

    assert first.status_code == 201
    assert changed.status_code == 409


def test_approval_fingerprint_includes_employee_id() -> None:
    draft = make_draft()

    assert fingerprint_plan_content(1, draft) != fingerprint_plan_content(2, draft)


def test_approval_is_scoped_to_route_employee_and_body_cannot_override_it(
    approval_api_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = approval_api_context
    employee_a = create_employee(session_factory, "scope-a@example.test")
    employee_b = create_employee(session_factory, "scope-b@example.test")
    approval_id = uuid4()
    created = approve_request(client, employee_a, request_payload(approval_id))
    reused_for_other_employee = approve_request(
        client,
        employee_b,
        request_payload(approval_id),
    )
    body_employee_override = approve_request(
        client,
        employee_b,
        {**request_payload(uuid4()), "employee_id": employee_a},
    )

    assert created.status_code == 201
    assert reused_for_other_employee.status_code == 409
    assert body_employee_override.status_code == 422


def test_invalid_edited_dependency_is_rejected_without_writes(
    approval_api_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = approval_api_context
    employee_id = create_employee(session_factory, "invalid-dependency@example.test")
    payload = request_payload(uuid4())
    payload["tasks"][0]["depends_on"] = "configure_tools"

    response = approve_request(client, employee_id, payload)

    assert response.status_code == 422
    with session_factory() as db:
        assert db.scalar(select(func.count()).select_from(OnboardingPlan)) == 0
        assert db.scalar(select(func.count()).select_from(Task)) == 0


def test_missing_employee_returns_404(
    approval_api_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = approval_api_context

    response = approve_request(client, 99999, request_payload(uuid4()))

    assert response.status_code == 404


def test_approval_requires_admin_and_trusted_origin(
    approval_api_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = approval_api_context
    employee_id = create_employee(session_factory, "authorization@example.test")
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=21,
        role="employee",
        employee_id=employee_id,
    )
    non_admin = approve_request(client, employee_id, request_payload(uuid4()))
    missing_origin = client.post(
        f"/employees/{employee_id}/plans/ai-draft/approve",
        json=request_payload(uuid4()),
    )

    assert non_admin.status_code == 403
    assert missing_origin.status_code == 403


def test_unauthenticated_approval_returns_401(
    approval_api_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = approval_api_context
    employee_id = create_employee(session_factory, "unauthenticated@example.test")
    app.dependency_overrides.pop(get_current_user, None)

    response = approve_request(client, employee_id, request_payload(uuid4()))

    assert response.status_code == 401


def test_task_persistence_failure_rolls_back_plan_and_tasks(
    approval_api_context: tuple[TestClient, sessionmaker[Session]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, session_factory = approval_api_context
    employee_id = create_employee(session_factory, "rollback@example.test")
    db = session_factory()
    original_flush = db.flush

    def fail_when_task_is_pending(*args, **kwargs) -> None:
        if any(isinstance(instance, Task) for instance in db.new):
            raise RuntimeError("simulated task insert failure")
        original_flush(*args, **kwargs)

    monkeypatch.setattr(db, "flush", fail_when_task_is_pending)
    try:
        with pytest.raises(PlanApprovalPersistenceError):
            approve_ai_plan_draft(db, employee_id, uuid4(), make_draft())
    finally:
        db.close()

    with session_factory() as check_db:
        assert check_db.scalar(select(func.count()).select_from(OnboardingPlan)) == 0
        assert check_db.scalar(select(func.count()).select_from(Task)) == 0


def test_unique_constraint_conflict_reloads_matching_concurrent_winner(
    approval_api_context: tuple[TestClient, sessionmaker[Session]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, session_factory = approval_api_context
    employee_id = create_employee(session_factory, "concurrent@example.test")
    approval_id = uuid4()
    draft = make_draft()
    with session_factory() as winner_db:
        winning_plan, created = approve_ai_plan_draft(
            winner_db,
            employee_id,
            approval_id,
            draft,
        )
        assert created is True

    real_find = ai_plan_approval._find_plan_by_approval_id
    find_calls = 0

    def hide_winner_for_initial_lookup(db: Session, key: UUID):
        nonlocal find_calls
        find_calls += 1
        if find_calls == 1:
            return None
        return real_find(db, key)

    monkeypatch.setattr(
        ai_plan_approval,
        "_find_plan_by_approval_id",
        hide_winner_for_initial_lookup,
    )
    with session_factory() as retry_db:
        retried_plan, created = approve_ai_plan_draft(
            retry_db,
            employee_id,
            approval_id,
            draft,
        )

    assert created is False
    assert retried_plan.id == winning_plan.id
    assert find_calls == 2


def test_unique_constraint_exists_for_approval_ids() -> None:
    constraints = {constraint.name for constraint in OnboardingPlan.__table__.constraints}

    assert "uq_onboarding_plans_approval_id" in constraints
