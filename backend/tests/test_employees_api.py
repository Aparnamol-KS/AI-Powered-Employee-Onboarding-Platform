from types import SimpleNamespace
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import pytest

from backend.app.database import Base, get_db
from backend.app.dependencies.auth import get_current_user
from backend.app.main import app
from backend.app.models import (
    CompanyDocument,
    Employee,
    Invitation,
    ManagerAssignment,
    OnboardingPlan,
    OnboardingTemplate,
    Task,
    User,
    UserSession,
)
from backend.app.services.onboarding_template_service import seed_onboarding_templates


@pytest.fixture
def test_session_factory(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("TRUSTED_FRONTEND_ORIGINS", "http://testserver")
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
    TestSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    with TestSessionLocal.begin() as db:
        seed_onboarding_templates(db)
    previous_overrides = app.dependency_overrides.copy()

    def override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1,
        role="admin",
        employee_id=None,
    )
    try:
        yield TestSessionLocal
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        test_engine.dispose()


@pytest.fixture
def client(test_session_factory):
    with TestClient(app) as test_client:
        yield test_client


def create_employee(
    client: TestClient,
    *,
    name: str = "Sam Employee",
    email: str = "sam@example.com",
    experience_level: str = "Fresher",
) -> int:
    response = client.post(
        "/employees",
        json={
            "name": name,
            "email": email,
            "department": "Engineering",
            "role": "Backend Developer",
            "experience_level": experience_level,
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def patch_employee(
    client: TestClient,
    employee_id: int,
    payload: dict[str, object],
) -> object:
    return client.patch(
        f"/employees/{employee_id}",
        headers={"Origin": "http://testserver"},
        json=payload,
    )


def delete_employee_request(
    client: TestClient,
    employee_id: int,
    *,
    trusted_origin: bool = True,
):
    headers = {"Origin": "http://testserver"} if trusted_origin else {}
    return client.delete(f"/employees/{employee_id}", headers=headers)


def test_create_employee(client: TestClient, test_session_factory) -> None:
    response = client.post(
        "/employees",
        json={
            "name": "Sam Employee",
            "email": "sam@example.com",
            "department": "Engineering",
            "role": "Backend Developer",
            "experience_level": "1-3 years",
        },
    )

    assert response.status_code == 201
    employee = response.json()
    assert employee["id"] == 1
    assert employee["name"] == "Sam Employee"
    assert employee["email"] == "sam@example.com"
    assert employee["department"] == "Engineering"
    assert employee["role"] == "Backend Developer"
    assert employee["experience_level"] == "1-3 years"
    assert employee["is_active"] is True
    assert employee["created_at"]
    assert "account_status" not in employee

    with test_session_factory() as db:
        assert db.query(User).count() == 0


def test_delete_employee_removes_owned_data_and_preserves_shared_data(
    client: TestClient,
    test_session_factory,
) -> None:
    with test_session_factory.begin() as db:
        template = db.scalar(select(OnboardingTemplate).limit(1))
        assert template is not None
        employee = Employee(
            name="Delete Me",
            email="delete-me@example.test",
            department=template.department,
            role=template.role,
            template_id=template.id,
        )
        other_employee = Employee(
            name="Keep Me",
            email="keep-me@example.test",
            department=template.department,
            role=template.role,
            template_id=template.id,
        )
        admin_user = User(
            email="deletion-admin@example.test",
            password_hash="not-used-in-test",
            role="admin",
        )
        linked_manager = User(
            email=employee.email,
            password_hash="not-used-in-test",
            role="manager",
        )
        other_manager = User(
            email="other-manager@example.test",
            password_hash="not-used-in-test",
            role="manager",
        )
        db.add_all([employee, other_employee, admin_user, linked_manager, other_manager])
        db.flush()

        owned_plan = OnboardingPlan(employee_id=employee.id, title="Owned plan")
        other_plan = OnboardingPlan(employee_id=other_employee.id, title="Other plan")
        db.add_all([owned_plan, other_plan])
        db.flush()
        owned_task = Task(plan_id=owned_plan.id, title="Owned task", position=1)
        other_task = Task(plan_id=other_plan.id, title="Other task", position=1)
        db.add_all([owned_task, other_task])

        linked_manager.employee_id = employee.id
        linked_manager.employee = employee
        db.add_all(
            [
                UserSession(
                    user=linked_manager,
                    token_hash="delete-linked-session",
                    last_seen_at=datetime.now(timezone.utc),
                    expires_at=datetime.now(timezone.utc) + timedelta(days=1),
                ),
                Invitation(
                    email=employee.email,
                    role="employee",
                    employee_id=employee.id,
                    token_hash="delete-employee-invitation",
                    created_by_user_id=admin_user.id,
                    expires_at=datetime.now(timezone.utc) + timedelta(days=1),
                ),
                Invitation(
                    email="unrelated-invite@example.test",
                    role="employee",
                    employee_id=None,
                    token_hash="preserve-unrelated-invitation",
                    created_by=linked_manager,
                    expires_at=datetime.now(timezone.utc) + timedelta(days=1),
                ),
                ManagerAssignment(manager=admin_user, employee=employee),
                ManagerAssignment(manager=linked_manager, employee=other_employee),
                ManagerAssignment(manager=other_manager, employee=other_employee),
                CompanyDocument(
                    document_name="shared-policy.md",
                    normalized_name="shared-policy.md",
                    media_type="text/markdown",
                    status="completed",
                ),
            ]
        )
        db.flush()
        employee_id = employee.id
        other_employee_id = other_employee.id
        owned_plan_id = owned_plan.id
        other_plan_id = other_plan.id
        owned_task_id = owned_task.id
        other_task_id = other_task.id
        template_id = template.id
        admin_user_id = admin_user.id
        linked_manager_id = linked_manager.id
        other_manager_id = other_manager.id

    response = delete_employee_request(client, employee_id)

    assert response.status_code == 204
    with test_session_factory() as db:
        assert db.get(Employee, employee_id) is None
        assert db.get(User, linked_manager_id) is None
        assert db.scalar(
            select(UserSession).where(
                UserSession.token_hash == "delete-linked-session"
            )
        ) is None
        assert db.get(OnboardingPlan, owned_plan_id) is None
        assert db.get(Task, owned_task_id) is None
        assert db.get(Employee, other_employee_id) is not None
        assert db.get(OnboardingPlan, other_plan_id) is not None
        assert db.get(Task, other_task_id) is not None
        assert db.get(OnboardingTemplate, template_id) is not None
        assert db.query(CompanyDocument).count() == 1
        assert db.scalar(
            select(Invitation).where(
                Invitation.token_hash == "delete-employee-invitation"
            )
        ) is None
        retained_invitation = db.scalar(
            select(Invitation).where(
                Invitation.token_hash == "preserve-unrelated-invitation"
            )
        )
        assert retained_invitation is not None
        assert retained_invitation.created_by_user_id is None
        assignments = db.scalars(select(ManagerAssignment)).all()
        assert len(assignments) == 1
        assert assignments[0].manager_user_id == other_manager_id
        assert assignments[0].employee_id == other_employee_id
        assert db.get(User, admin_user_id) is not None


def test_delete_employee_preserves_linked_admin_account_and_session(
    client: TestClient,
    test_session_factory,
) -> None:
    with test_session_factory.begin() as db:
        employee = Employee(
            name="Admin Profile",
            email="admin-profile@example.test",
            department="Engineering",
            role="Administrator",
        )
        admin_user = User(
            email="linked-admin@example.test",
            password_hash="not-used-in-test",
            role="admin",
            employee=employee,
        )
        db.add(admin_user)
        db.flush()
        session = UserSession(
            user=admin_user,
            token_hash="preserved-admin-session",
            last_seen_at=datetime.now(timezone.utc),
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
        db.add(session)
        db.flush()
        employee_id = employee.id
        admin_user_id = admin_user.id
        session_id = session.id

    response = delete_employee_request(client, employee_id)

    assert response.status_code == 204
    with test_session_factory() as db:
        retained_admin = db.get(User, admin_user_id)
        assert retained_admin is not None
        assert retained_admin.role == "admin"
        assert retained_admin.employee_id is None
        assert db.get(UserSession, session_id) is not None


def test_delete_employee_failure_rolls_back_all_deletions(
    client: TestClient,
    test_session_factory,
) -> None:
    employee_id = create_employee(client, email="rollback-delete@example.com")
    with test_session_factory.begin() as db:
        plan = OnboardingPlan(employee_id=employee_id, title="Rollback plan")
        db.add(plan)
        db.flush()
        task = Task(plan_id=plan.id, title="Rollback task", position=1)
        db.add(task)
        db.flush()
        plan_id = plan.id
        task_id = task.id

    def fail_employee_delete(mapper, connection, employee) -> None:
        raise RuntimeError("simulated delete failure")

    event.listen(Employee, "before_delete", fail_employee_delete)
    try:
        response = delete_employee_request(client, employee_id)
    finally:
        event.remove(Employee, "before_delete", fail_employee_delete)

    assert response.status_code == 500
    with test_session_factory() as db:
        assert db.get(Employee, employee_id) is not None
        assert db.get(OnboardingPlan, plan_id) is not None
        assert db.get(Task, task_id) is not None


def test_delete_employee_requires_admin_and_trusted_origin(
    client: TestClient,
    test_session_factory,
) -> None:
    employee_id = create_employee(client, email="authorization-delete@example.com")
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=25,
        role="manager",
        employee_id=None,
    )

    non_admin_response = delete_employee_request(client, employee_id)

    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1,
        role="admin",
        employee_id=None,
    )
    missing_origin_response = delete_employee_request(
        client,
        employee_id,
        trusted_origin=False,
    )

    assert non_admin_response.status_code == 403
    assert missing_origin_response.status_code == 403
    with test_session_factory() as db:
        assert db.get(Employee, employee_id) is not None


def test_delete_employee_returns_404_for_missing_record(client: TestClient) -> None:
    response = delete_employee_request(client, 999999)

    assert response.status_code == 404


def test_delete_employee_requires_authentication(
    client: TestClient,
    test_session_factory,
) -> None:
    employee_id = create_employee(client, email="unauthenticated-delete@example.com")
    app.dependency_overrides.pop(get_current_user, None)

    response = delete_employee_request(client, employee_id)

    assert response.status_code == 401
    with test_session_factory() as db:
        assert db.get(Employee, employee_id) is not None


def test_create_employee_with_profile_fields(client: TestClient) -> None:
    response = client.post(
        "/employees",
        json={
            "name": "Morgan Profile",
            "email": "morgan@example.com",
            "department": "Engineering",
            "role": "Backend Developer",
            "experience_level": "3-5 years",
            "previous_experience": "  Backend API development  ",
            "technical_skills": [" Python ", "python", " SQL "],
            "technology_stack": ["FastAPI", " PostgreSQL "],
            "joining_date": "2027-01-15",
        },
    )

    assert response.status_code == 201
    assert response.json()["experience_level"] == "3-5 years"
    assert response.json()["previous_experience"] == "Backend API development"
    assert response.json()["technical_skills"] == ["Python", "SQL"]
    assert response.json()["technology_stack"] == ["FastAPI", "PostgreSQL"]
    assert response.json()["joining_date"] == "2027-01-15"


def test_create_employee_allows_optional_profile_fields_to_be_omitted(
    client: TestClient,
) -> None:
    response = client.post(
        "/employees",
        json={
            "name": "Optional Profile",
            "email": "optional@example.com",
            "department": "Engineering",
            "role": "Backend Developer",
            "experience_level": "Fresher",
        },
    )

    assert response.status_code == 201
    assert response.json()["experience_level"] == "Fresher"
    assert "previous_experience" not in response.json()
    assert "technical_skills" not in response.json()
    assert "technology_stack" not in response.json()
    assert "joining_date" not in response.json()


def test_create_employee_requires_valid_experience_level(client: TestClient) -> None:
    payload = {
        "name": "Experience Required",
        "email": "experience@example.com",
        "department": "Engineering",
        "role": "Backend Developer",
    }
    missing_level = client.post("/employees", json=payload)
    invalid_level = client.post(
        "/employees",
        json={**payload, "email": "invalid-level@example.com", "experience_level": "Expert"},
    )

    assert missing_level.status_code == 422
    assert invalid_level.status_code == 422


def test_employee_profile_update_preserves_onboarding_records(
    client: TestClient,
    test_session_factory,
) -> None:
    employee_id = create_employee(client)
    with test_session_factory() as db:
        plan = OnboardingPlan(employee_id=employee_id, title="Existing plan")
        db.add(plan)
        db.flush()
        task = Task(plan_id=plan.id, title="Existing task", position=1)
        db.add(task)
        db.commit()
        plan_id = plan.id
        task_id = task.id

    response = patch_employee(
        client,
        employee_id,
        {
            "experience_level": "1-3 years",
            "previous_experience": "Support engineering",
            "technical_skills": ["Python", "SQL"],
            "technology_stack": ["FastAPI", "PostgreSQL"],
            "joining_date": "2027-02-01",
        },
    )

    assert response.status_code == 200
    assert response.json()["experience_level"] == "1-3 years"
    assert response.json()["technical_skills"] == ["Python", "SQL"]
    assert response.json()["technology_stack"] == ["FastAPI", "PostgreSQL"]
    assert response.json()["joining_date"] == "2027-02-01"
    listed = client.get("/employees").json()
    assert listed[0]["id"] == employee_id
    assert listed[0]["previous_experience"] == "Support engineering"

    with test_session_factory() as db:
        assert db.get(OnboardingPlan, plan_id).title == "Existing plan"
        assert db.get(Task, task_id).title == "Existing task"


def test_legacy_employee_with_null_experience_remains_editable(
    client: TestClient,
    test_session_factory,
) -> None:
    with test_session_factory() as db:
        employee = Employee(
            name="Legacy Employee",
            email="legacy@example.com",
            department="Engineering",
            role="Backend Developer",
        )
        db.add(employee)
        db.commit()
        employee_id = employee.id

    response = patch_employee(client, employee_id, {"name": "Updated Legacy Employee"})

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Legacy Employee"
    with test_session_factory() as db:
        employee = db.get(Employee, employee_id)
        assert employee.name == "Updated Legacy Employee"
        assert employee.experience_level is None


def test_employee_experience_level_cannot_be_cleared_after_it_is_set(
    client: TestClient,
) -> None:
    employee_id = create_employee(client, experience_level="1-3 years")

    response = patch_employee(client, employee_id, {"experience_level": None})

    assert response.status_code == 422


def test_create_employee_with_active_matching_template(client: TestClient) -> None:
    templates = client.get("/onboarding-templates").json()
    template = next(item for item in templates if item["code"] == "backend-developer")

    response = client.post(
        "/employees",
        json={
            "name": "Taylor Employee",
            "email": "taylor@example.com",
            "department": template["department"],
            "role": template["role"],
            "experience_level": "Fresher",
            "template_id": template["id"],
        },
    )

    assert response.status_code == 201
    assert response.json()["template_id"] == template["id"]
    assert response.json()["onboarding_template"]["name"] == template["name"]


def test_create_employee_rejects_inactive_template(
    client: TestClient,
    test_session_factory,
) -> None:
    templates = client.get("/onboarding-templates").json()
    template = next(item for item in templates if item["code"] == "backend-developer")
    with test_session_factory.begin() as db:
        db.get(OnboardingTemplate, template["id"]).is_active = False

    response = client.post(
        "/employees",
        json={
            "name": "Taylor Employee",
            "email": "taylor@example.com",
            "department": template["department"],
            "role": template["role"],
            "experience_level": "Fresher",
            "template_id": template["id"],
        },
    )

    assert response.status_code == 422


def test_create_employee_rejects_mismatched_template(client: TestClient) -> None:
    templates = client.get("/onboarding-templates").json()
    backend_template = next(
        item for item in templates if item["code"] == "backend-developer"
    )

    response = client.post(
        "/employees",
        json={
            "name": "Taylor Employee",
            "email": "taylor@example.com",
            "department": "AI & Data",
            "role": "Data Analyst",
            "experience_level": "Fresher",
            "template_id": backend_template["id"],
        },
    )

    assert response.status_code == 422


def test_employee_template_update_and_incompatible_role_change_clear_selection(
    client: TestClient,
) -> None:
    employee_id = create_employee(client)
    templates = client.get("/onboarding-templates").json()
    frontend_template = next(
        item for item in templates if item["code"] == "frontend-developer"
    )

    mismatch = patch_employee(
        client,
        employee_id,
        {"template_id": frontend_template["id"]},
    )
    assert mismatch.status_code == 422

    selected = patch_employee(
        client,
        employee_id,
        {"template_id": next(item["id"] for item in templates if item["code"] == "backend-developer")},
    )
    assert selected.status_code == 200
    assert selected.json()["template_id"] is not None

    changed_role = patch_employee(client, employee_id, {"role": "Product Designer"})
    assert changed_role.status_code == 200
    assert changed_role.json().get("template_id") is None


def test_employee_update_rejects_inactive_template(
    client: TestClient,
    test_session_factory,
) -> None:
    employee_id = create_employee(client)
    templates = client.get("/onboarding-templates").json()
    backend_template = next(
        item for item in templates if item["code"] == "backend-developer"
    )
    with test_session_factory.begin() as db:
        db.get(OnboardingTemplate, backend_template["id"]).is_active = False

    response = patch_employee(
        client,
        employee_id,
        {"template_id": backend_template["id"]},
    )

    assert response.status_code == 422


def test_list_employees(client: TestClient) -> None:
    client.post(
        "/employees",
        json={
            "name": "Sam Employee",
            "email": "sam@example.com",
            "department": "Engineering",
            "role": "Backend Developer",
            "experience_level": "Fresher",
        },
    )
    client.post(
        "/employees",
        json={
            "name": "Taylor Employee",
            "email": "taylor@example.com",
            "department": "People",
            "role": "HR Specialist",
            "experience_level": "Fresher",
        },
    )

    response = client.get("/employees")

    assert response.status_code == 200
    assert [employee["email"] for employee in response.json()] == [
        "sam@example.com",
        "taylor@example.com",
    ]


def test_admin_employee_list_includes_new_profile_without_account_or_plan(
    client: TestClient,
) -> None:
    existing_id = create_employee(client)
    initial = client.get("/employees")
    assert initial.status_code == 200
    assert [employee["id"] for employee in initial.json()] == [existing_id]

    new_id = create_employee(client, name="New Starter", email="starter@example.com")

    refreshed = client.get("/employees")
    assert refreshed.status_code == 200
    assert [employee["id"] for employee in refreshed.json()] == [existing_id, new_id]
    assert refreshed.json()[-1]["account_status"] == "no_account"
    plans = client.get(f"/employees/{new_id}/plans")
    assert plans.status_code == 200
    assert plans.json() == []


def as_user(*, role: str, user_id: int = 1, employee_id: int | None = None) -> None:
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=user_id,
        role=role,
        employee_id=employee_id,
    )


def test_create_employee_rejects_invalid_request(client: TestClient) -> None:
    response = client.post(
        "/employees",
        json={
            "name": "Sam Employee",
            "email": "sam@example.com",
            "department": "Engineering",
            "experience_level": "Fresher",
        },
    )

    assert response.status_code == 422


def test_create_employee_rejects_duplicate_email_and_rolls_back(
    client: TestClient,
) -> None:
    payload = {
        "name": "Sam Employee",
        "email": "sam@example.com",
        "department": "Engineering",
        "role": "Backend Developer",
        "experience_level": "Fresher",
    }
    first_response = client.post("/employees", json=payload)
    duplicate_response = client.post("/employees", json=payload)

    assert first_response.status_code == 201
    assert duplicate_response.status_code == 409
    assert duplicate_response.json() == {
        "detail": "An employee with this email already exists."
    }

    list_response = client.get("/employees")
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1


def test_admin_can_create_and_list_all_employees(client: TestClient) -> None:
    first_id = create_employee(client)
    second_id = create_employee(
        client,
        name="Taylor Employee",
        email="taylor@example.com",
    )

    response = client.get("/employees")

    assert response.status_code == 200
    assert [employee["id"] for employee in response.json()] == [first_id, second_id]


@pytest.mark.parametrize("role", ["employee", "manager"])
def test_non_admin_cannot_create_employees(client: TestClient, role: str) -> None:
    as_user(role=role, employee_id=1 if role == "employee" else None)

    response = client.post(
        "/employees",
        json={
            "name": "New Employee",
            "email": "new@example.com",
            "department": "Engineering",
            "role": "Developer",
            "experience_level": "Fresher",
        },
    )

    assert response.status_code == 403


def test_employee_can_list_only_their_own_employee_record(
    client: TestClient,
) -> None:
    own_id = create_employee(client)
    create_employee(
        client,
        name="Taylor Employee",
        email="taylor@example.com",
    )
    as_user(role="employee", employee_id=own_id)

    response = client.get("/employees")

    assert response.status_code == 200
    assert [employee["id"] for employee in response.json()] == [own_id]
    assert response.json()[0]["email"] == "sam@example.com"


def test_employee_without_linked_record_gets_empty_employee_list(
    client: TestClient,
) -> None:
    create_employee(client)
    as_user(role="employee", employee_id=None)

    response = client.get("/employees")

    assert response.status_code == 200
    assert response.json() == []


def test_manager_can_list_only_explicitly_assigned_employees(
    client: TestClient,
    test_session_factory,
) -> None:
    assigned_employee_id = create_employee(client)
    unassigned_employee_id = create_employee(
        client,
        name="Taylor Employee",
        email="taylor@example.com",
    )

    with test_session_factory() as db:
        manager = User(
            email="manager@example.com",
            password_hash="unused-test-hash",
            role="manager",
            is_active=True,
        )
        db.add(manager)
        db.flush()
        db.add(
            ManagerAssignment(
                manager_user_id=manager.id,
                employee_id=assigned_employee_id,
            )
        )
        db.commit()
        manager_id = manager.id
    as_user(role="manager", user_id=manager_id)

    response = client.get("/employees")

    assert response.status_code == 200
    assert [employee["id"] for employee in response.json()] == [assigned_employee_id]
    assert unassigned_employee_id not in [
        employee["id"] for employee in response.json()
    ]


def test_employee_endpoints_require_authentication(client: TestClient) -> None:
    create_employee(client)
    app.dependency_overrides.pop(get_current_user, None)

    create_response = client.post(
        "/employees",
        json={
            "name": "New Employee",
            "email": "new@example.com",
            "department": "Engineering",
            "role": "Developer",
            "experience_level": "Fresher",
        },
    )
    list_response = client.get("/employees")
    patch_response = patch_employee(client, 1, {"name": "Changed"})

    assert create_response.status_code == 401
    assert list_response.status_code == 401
    assert patch_response.status_code == 401


def test_employee_update_requires_trusted_origin(client: TestClient) -> None:
    employee_id = create_employee(client)

    response = client.patch(
        f"/employees/{employee_id}",
        json={"name": "Changed"},
    )

    assert response.status_code == 403


def test_admin_employee_list_reports_explicit_account_statuses(
    client: TestClient,
    test_session_factory,
) -> None:
    activated_id = create_employee(client, name="Activated", email="activated@example.com")
    pending_id = create_employee(client, name="Pending", email="pending@example.com")
    no_account_id = create_employee(client, name="No Account", email="no-account@example.com")
    expired_invite_id = create_employee(client, name="Expired", email="expired@example.com")
    matching_only_id = create_employee(
        client,
        name="Unlinked User",
        email="unlinked@example.com",
    )

    with test_session_factory() as db:
        db.add(
            User(
                email="activated-user@example.com",
                password_hash="test-hash",
                role="employee",
                employee_id=activated_id,
            )
        )
        db.add(
            Invitation(
                email="pending@example.com",
                role="employee",
                employee_id=pending_id,
                token_hash="pending-token-hash",
                expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            )
        )
        db.add(
            Invitation(
                email="expired@example.com",
                role="employee",
                employee_id=expired_invite_id,
                token_hash="expired-token-hash",
                expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
            )
        )
        db.add(
            User(
                email="unlinked@example.com",
                password_hash="test-hash",
                role="employee",
                employee_id=None,
            )
        )
        db.commit()

    response = client.get("/employees")

    assert response.status_code == 200
    statuses = {item["id"]: item["account_status"] for item in response.json()}
    assert statuses[activated_id] == "activated"
    assert statuses[pending_id] == "invitation_pending"
    assert statuses[no_account_id] == "no_account"
    assert statuses[expired_invite_id] == "no_account"
    assert statuses[matching_only_id] == "no_account"
    invitation_eligibility = {
        item["id"]: item["invitation_eligible"] for item in response.json()
    }
    assert invitation_eligibility[activated_id] is False
    assert invitation_eligibility[pending_id] is False
    assert invitation_eligibility[no_account_id] is True
    assert invitation_eligibility[expired_invite_id] is True
    assert invitation_eligibility[matching_only_id] is False
    assert set(response.json()[0]) == {
        "id", "name", "email", "department", "role", "is_active",
        "experience_level", "created_at", "account_status", "invitation_eligible",
    }


def test_employee_list_does_not_expose_account_status(
    client: TestClient,
) -> None:
    employee_id = create_employee(client)
    as_user(role="employee", employee_id=employee_id)

    response = client.get("/employees")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert "account_status" not in response.json()[0]
    assert "invitation_eligible" not in response.json()[0]


def test_admin_can_partially_update_employee(client: TestClient) -> None:
    employee_id = create_employee(client)

    response = patch_employee(client, employee_id, {"department": "Platform Engineering"})

    assert response.status_code == 200
    assert response.json()["department"] == "Platform Engineering"
    assert response.json()["name"] == "Sam Employee"
    assert "account_status" not in response.json()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"name": "   "},
        {"department": ""},
        {"role": None},
        {"email": "not-an-email"},
        {"unknown": "field"},
    ],
)
def test_employee_update_validates_partial_fields(
    client: TestClient,
    payload: dict[str, object],
) -> None:
    employee_id = create_employee(client)

    response = patch_employee(client, employee_id, payload)

    assert response.status_code == 422


def test_employee_update_returns_not_found(client: TestClient) -> None:
    response = patch_employee(client, 999, {"name": "Updated"})

    assert response.status_code == 404


def test_employee_update_rejects_duplicate_email(client: TestClient) -> None:
    employee_id = create_employee(client)
    create_employee(client, name="Taylor", email="taylor@example.com")

    response = patch_employee(client, employee_id, {"email": "taylor@example.com"})

    assert response.status_code == 409


@pytest.mark.parametrize("role", ["employee", "manager"])
def test_non_admin_cannot_update_employee(
    client: TestClient,
    role: str,
) -> None:
    employee_id = create_employee(client)
    as_user(role=role, employee_id=employee_id if role == "employee" else None)

    response = patch_employee(client, employee_id, {"name": "Changed"})

    assert response.status_code == 403


def test_employee_email_cannot_change_while_linked_to_user(
    client: TestClient,
    test_session_factory,
) -> None:
    employee_id = create_employee(client)
    with test_session_factory() as db:
        user = User(
            email="sam@example.com",
            password_hash="test-hash",
            role="employee",
            employee_id=employee_id,
        )
        db.add(user)
        db.commit()
        user_id = user.id

    response = patch_employee(client, employee_id, {"email": "new@example.com"})

    assert response.status_code == 409
    with test_session_factory() as db:
        assert db.get(Employee, employee_id).email == "sam@example.com"
        assert db.get(User, user_id).employee_id == employee_id


def test_employee_email_cannot_change_while_linked_invitation_is_pending(
    client: TestClient,
    test_session_factory,
) -> None:
    employee_id = create_employee(client)
    with test_session_factory() as db:
        db.add(
            Invitation(
                email="sam@example.com",
                role="employee",
                employee_id=employee_id,
                token_hash="linked-pending-token-hash",
                expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            )
        )
        db.commit()

    response = patch_employee(client, employee_id, {"email": "new@example.com"})

    assert response.status_code == 409
    with test_session_factory() as db:
        assert db.get(Employee, employee_id).email == "sam@example.com"


def test_employee_email_change_does_not_orphan_unlinked_pending_invitation(
    client: TestClient,
    test_session_factory,
) -> None:
    employee_id = create_employee(client)
    with test_session_factory() as db:
        db.add(
            Invitation(
                email="sam@example.com",
                role="employee",
                employee_id=None,
                token_hash="unlinked-pending-token-hash",
                expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            )
        )
        db.commit()

    response = patch_employee(client, employee_id, {"email": "new@example.com"})

    assert response.status_code == 409
    with test_session_factory() as db:
        assert db.get(Employee, employee_id).email == "sam@example.com"
