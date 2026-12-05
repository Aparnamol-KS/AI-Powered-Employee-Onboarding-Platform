from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.dependencies.auth import get_current_user
from backend.app.main import app
from backend.app.models import Employee, OnboardingPlan, OnboardingTemplate, OnboardingTemplateTask, Task
from backend.app.schemas.onboarding_template import OnboardingTemplateSeed
from backend.app.services.onboarding_template_service import (
    seed_onboarding_templates,
    template_matches_employee,
)
from backend.app.services.plan_templates import load_templates


@pytest.fixture
def test_session_factory():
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
    with TestClient(
        app,
        headers={"Origin": "http://localhost:5173"},
    ) as test_client:
        yield test_client


def create_employee(
    client: TestClient,
    role: str = "Backend Developer",
    department: str = "Engineering",
    *,
    assign_template: bool = True,
) -> int:
    payload = {
        "name": "Sam Employee",
        "email": "sam@example.com",
        "department": department,
        "role": role,
        "experience_level": "Fresher",
    }
    if assign_template:
        templates = client.get("/onboarding-templates").json()
        matching = next(
            (
                template
                for template in templates
                if template["department"].casefold() == department.casefold()
                and template["role"].casefold() == role.casefold()
            ),
            None,
        )
        if matching is not None:
            payload["template_id"] = matching["id"]

    response = client.post(
        "/employees",
        json=payload,
    )
    assert response.status_code == 201
    return response.json()["id"]


def make_template(tasks: list[dict]) -> dict:
    return {
        "code": "test-template",
        "name": "Test Onboarding Plan",
        "role": "Backend Developer",
        "department": "Engineering",
        "description": "A template used by focused validation tests.",
        "tasks": tasks,
    }


def test_both_role_templates_load_and_validate() -> None:
    templates = load_templates()

    assert {template.role for template in templates} == {
        "Backend Developer",
        "Frontend Developer",
        "AI/ML Engineer",
        "Data Analyst",
        "DevOps Engineer",
    }
    assert len(templates) == 5


def test_template_seed_is_idempotent(test_session_factory) -> None:
    with test_session_factory() as db:
        initial_templates = db.query(OnboardingTemplate).count()
        initial_tasks = db.query(OnboardingTemplateTask).count()
        assert initial_templates == 5
        assert initial_tasks > 0

        assert seed_onboarding_templates(db) == 0
        db.commit()
        assert db.query(OnboardingTemplate).count() == initial_templates
        assert db.query(OnboardingTemplateTask).count() == initial_tasks


def test_template_fit_ignores_case_and_surrounding_whitespace(
    test_session_factory,
) -> None:
    with test_session_factory() as db:
        template = db.query(OnboardingTemplate).filter_by(code="backend-developer").one()

        assert template_matches_employee(
            template,
            department=" engineering ",
            role="  bAcKeNd DeVeLoPeR  ",
        )
        assert not template_matches_employee(
            template,
            department="People",
            role="Backend Developer",
        )


def test_template_seed_validation_rejects_duplicate_task_keys() -> None:
    template = make_template(
        [
            {"key": "setup", "title": "Setup", "description": "Install tools.", "position": 1},
            {"key": "setup", "title": "Again", "description": "Repeat setup.", "position": 2},
        ]
    )

    with pytest.raises(ValueError, match="unique"):
        OnboardingTemplateSeed.model_validate(template)


@pytest.mark.parametrize(
    "dependency",
    ["missing", "second"],
)
def test_template_seed_rejects_missing_or_later_dependencies(
    dependency: str,
) -> None:
    template = make_template(
        [
            {
                "key": "first",
                "title": "First",
                "description": "First task.",
                "position": 1,
                "depends_on": dependency,
            },
            {"key": "second", "title": "Second", "description": "Second task.", "position": 2},
        ]
    )

    with pytest.raises(ValueError, match="earlier task"):
        OnboardingTemplateSeed.model_validate(template)


def test_template_seed_rejects_self_dependency() -> None:
    template = make_template(
        [
            {
                "key": "setup",
                "title": "Setup",
                "description": "Install tools.",
                "position": 1,
                "depends_on": "setup",
            }
        ]
    )

    with pytest.raises(ValueError, match="cannot depend on itself"):
        OnboardingTemplateSeed.model_validate(template)


@pytest.mark.parametrize(
    ("role", "department"),
    [("Product Manager", "Product"), ("Backend Developer", "People")],
)
def test_generation_returns_422_for_unsupported_role_or_department(
    client: TestClient,
    role: str,
    department: str,
) -> None:
    employee_id = create_employee(client, role, department)

    response = client.post(f"/employees/{employee_id}/plans/generate")

    assert response.status_code == 422
    assert response.json() == {
        "detail": "Select an active onboarding template for this employee before generating a plan."
    }


@pytest.mark.parametrize(
    ("role", "department"),
    [
        ("Backend Developer", "Engineering"),
        ("AI/ML Engineer", "AI & Data"),
        ("Frontend Developer", "Engineering"),
        ("Data Analyst", "AI & Data"),
        ("DevOps Engineer", "Infrastructure"),
    ],
)
def test_generation_creates_plan_tasks_and_dependencies(
    client: TestClient,
    role: str,
    department: str,
) -> None:
    employee_id = create_employee(client, role, department)
    templates = client.get("/onboarding-templates").json()
    template = next(
        item for item in templates
        if item["role"] == role and item["department"] == department
    )
    template_detail = client.get(f"/onboarding-templates/{template['id']}").json()

    response = client.post(f"/employees/{employee_id}/plans/generate")

    assert response.status_code == 201
    plan = response.json()
    assert plan["employee_id"] == employee_id
    assert plan["title"] == template["name"]
    assert [task["position"] for task in plan["tasks"]] == list(
        range(1, len(template_detail["tasks"]) + 1)
    )

    task_ids = {
        template_task["id"]: plan["tasks"][position]["id"]
        for position, template_task in enumerate(template_detail["tasks"])
    }
    for position, template_task in enumerate(template_detail["tasks"]):
        generated_task = plan["tasks"][position]
        expected_dependency_id = (
            task_ids[template_task["depends_on_task_id"]]
            if template_task["depends_on_task_id"] is not None
            else None
        )
        assert generated_task["depends_on_task_id"] == expected_dependency_id
        assert generated_task["plan_id"] == plan["id"]


def test_generation_returns_404_for_missing_employee(client: TestClient) -> None:
    response = client.post("/employees/999/plans/generate")

    assert response.status_code == 404


def test_generation_requires_an_explicit_employee_template(client: TestClient) -> None:
    employee_id = create_employee(client, assign_template=False)

    response = client.post(f"/employees/{employee_id}/plans/generate")

    assert response.status_code == 422
    assert "Select an active onboarding template" in response.json()["detail"]


def test_inactive_selected_template_returns_422_without_records(
    client: TestClient,
    test_session_factory,
) -> None:
    employee_id = create_employee(client)
    with test_session_factory.begin() as db:
        employee = db.get(Employee, employee_id)
        employee.onboarding_template.is_active = False

    response = client.post(f"/employees/{employee_id}/plans/generate")

    assert response.status_code == 422
    assert "template is unavailable" in response.json()["detail"]
    with test_session_factory() as db:
        assert db.scalar(select(func.count()).select_from(OnboardingPlan)) == 0
        assert db.scalar(select(func.count()).select_from(Task)) == 0


def test_duplicate_generation_for_same_template_returns_conflict(client: TestClient) -> None:
    employee_id = create_employee(client)

    first_response = client.post(f"/employees/{employee_id}/plans/generate")
    second_response = client.post(f"/employees/{employee_id}/plans/generate")

    assert first_response.status_code == 201
    assert second_response.status_code == 409
    assert second_response.json()["detail"] == (
        "This onboarding template has already been assigned to the employee."
    )


def test_generated_plan_records_template_id(client: TestClient) -> None:
    employee_id = create_employee(client)
    selected_template = next(
        template for template in client.get("/onboarding-templates").json()
        if template["role"] == "Backend Developer"
        and template["department"] == "Engineering"
    )

    response = client.post(f"/employees/{employee_id}/plans/generate")

    assert response.status_code == 201
    assert response.json()["template_id"] == selected_template["id"]


def test_different_templates_can_be_assigned_to_same_employee(
    client: TestClient,
    test_session_factory,
) -> None:
    employee_id = create_employee(client)
    templates = client.get("/onboarding-templates").json()
    devops = next(template for template in templates if template["role"] == "DevOps Engineer")
    first = client.post(f"/employees/{employee_id}/plans/generate")
    assert first.status_code == 201
    first_plan_id = first.json()["id"]
    original_template_id = first.json()["template_id"]

    with test_session_factory() as db:
        first_plan = db.get(OnboardingPlan, first_plan_id)
        original_plan_data = (
            first_plan.employee_id,
            first_plan.template_id,
            first_plan.title,
            first_plan.created_at,
        )
        original_tasks = [
            (
                task.id,
                task.title,
                task.description,
                task.position,
                task.status,
                task.depends_on_task_id,
                task.completed_at,
            )
            for task in sorted(first_plan.tasks, key=lambda task: (task.position, task.id))
        ]

    updated = client.patch(
        f"/employees/{employee_id}",
        json={
            "template_id": devops["id"],
            "department": devops["department"],
            "role": devops["role"],
        },
    )
    assert updated.status_code == 200
    assert updated.json()["department"] == devops["department"]
    assert updated.json()["role"] == devops["role"]

    with test_session_factory() as db:
        first_plan = db.get(OnboardingPlan, first_plan_id)
        assert (
            first_plan.employee_id,
            first_plan.template_id,
            first_plan.title,
            first_plan.created_at,
        ) == original_plan_data
        assert [
            (
                task.id,
                task.title,
                task.description,
                task.position,
                task.status,
                task.depends_on_task_id,
                task.completed_at,
            )
            for task in sorted(first_plan.tasks, key=lambda task: (task.position, task.id))
        ] == original_tasks
        assert db.scalar(select(func.count()).select_from(OnboardingPlan)) == 1

    second = client.post(f"/employees/{employee_id}/plans/generate")
    assert second.status_code == 201
    assert second.json()["template_id"] == devops["id"]
    assert client.post(f"/employees/{employee_id}/plans/generate").status_code == 409

    restored = client.patch(
        f"/employees/{employee_id}",
        json={
            "template_id": original_template_id,
            "department": "Engineering",
            "role": "Backend Developer",
        },
    )
    assert restored.status_code == 200
    assert client.post(f"/employees/{employee_id}/plans/generate").status_code == 409

    with test_session_factory() as db:
        assert db.scalar(select(func.count()).select_from(OnboardingPlan)) == 2


def test_different_employees_can_receive_same_template(client: TestClient) -> None:
    first_id = create_employee(client)
    first_template = client.get("/employees").json()[0]["template_id"]
    second_response = client.post(
        "/employees",
        json={
            "name": "Another Employee",
            "email": "another@example.com",
            "department": "Engineering",
            "role": "Backend Developer",
            "experience_level": "Fresher",
            "template_id": first_template,
        },
    )
    assert second_response.status_code == 201

    first_plan = client.post(f"/employees/{first_id}/plans/generate")
    second_plan = client.post(
        f"/employees/{second_response.json()['id']}/plans/generate"
    )

    assert first_plan.status_code == 201
    assert second_plan.status_code == 201


def test_completed_plan_still_prevents_duplicate_assignment(
    client: TestClient,
    test_session_factory,
) -> None:
    employee_id = create_employee(client)
    generated = client.post(f"/employees/{employee_id}/plans/generate")
    assert generated.status_code == 201
    with test_session_factory.begin() as db:
        plan = db.get(OnboardingPlan, generated.json()["id"])
        for task in plan.tasks:
            task.status = "completed"

    assert client.post(f"/employees/{employee_id}/plans/generate").status_code == 409


def test_database_unique_constraint_is_final_duplicate_guard(
    test_session_factory,
) -> None:
    with test_session_factory() as db:
        employee = Employee(
            name="Constraint Employee",
            email="constraint@example.com",
            department="Engineering",
            role="Backend Developer",
        )
        db.add(employee)
        db.flush()
        template = db.scalar(select(OnboardingTemplate).where(OnboardingTemplate.code == "backend-developer"))
        db.add(OnboardingPlan(employee_id=employee.id, template_id=template.id, title="First"))
        db.commit()
        db.add(OnboardingPlan(employee_id=employee.id, template_id=template.id, title="Concurrent duplicate"))
        with pytest.raises(IntegrityError):
            db.commit()
