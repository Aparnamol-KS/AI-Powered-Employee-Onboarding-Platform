import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.dependencies.auth import get_current_user
from backend.app.main import app
from backend.app.models import OnboardingPlan, Task
from backend.app.schemas.plan_template import PlanTemplate
from backend.app.services import plan_templates
from backend.app.services.plan_templates import (
    UnsupportedRoleError,
    find_template,
    load_templates,
)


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
) -> int:
    response = client.post(
        "/employees",
        json={
            "name": "Sam Employee",
            "email": "sam@example.com",
            "department": department,
            "role": role,
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def write_template(directory, template: dict) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "test_template.json").write_text(
        json.dumps(template),
        encoding="utf-8",
    )


def make_template(tasks: list[dict]) -> dict:
    return {
        "role": "Backend Developer",
        "department": "Engineering",
        "plan_title": "Test Onboarding Plan",
        "tasks": tasks,
    }


def test_both_role_templates_load_and_validate() -> None:
    templates = load_templates()

    assert {template.role for template in templates} == {
        "Backend Developer",
        "AI Engineer",
    }


def test_role_matching_ignores_case_and_surrounding_whitespace() -> None:
    template = find_template("  bAcKeNd DeVeLoPeR  ", " engineering ")

    assert template.role == "Backend Developer"


def test_department_matching_ignores_case_and_surrounding_whitespace() -> None:
    template = find_template("AI ENGINEER", " ai engineering ")

    assert template.role == "AI Engineer"
    assert template.department == "AI Engineering"


def test_template_with_wrong_department_does_not_match() -> None:
    with pytest.raises(UnsupportedRoleError):
        find_template("Backend Developer", "People")


def test_plan_template_rejects_duplicate_task_keys() -> None:
    template = make_template(
        [
            {"key": "setup", "title": "Setup", "description": "Install tools."},
            {"key": "setup", "title": "Again", "description": "Repeat setup."},
        ]
    )

    with pytest.raises(ValueError, match="Duplicate task key"):
        PlanTemplate.model_validate(template)


@pytest.mark.parametrize(
    "dependency",
    ["missing", "second"],
)
def test_plan_template_rejects_missing_or_later_dependencies(
    dependency: str,
) -> None:
    template = make_template(
        [
            {
                "key": "first",
                "title": "First",
                "description": "First task.",
                "depends_on": dependency,
            },
            {"key": "second", "title": "Second", "description": "Second task."},
        ]
    )

    with pytest.raises(ValueError, match="previous task key"):
        PlanTemplate.model_validate(template)


def test_plan_template_rejects_self_dependency() -> None:
    template = make_template(
        [
            {
                "key": "setup",
                "title": "Setup",
                "description": "Install tools.",
                "depends_on": "setup",
            }
        ]
    )

    with pytest.raises(ValueError, match="cannot depend on itself"):
        PlanTemplate.model_validate(template)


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
        "detail": "No onboarding template is available for this employee."
    }


@pytest.mark.parametrize(
    ("role", "department"),
    [
        ("Backend Developer", "Engineering"),
        ("AI Engineer", "AI Engineering"),
    ],
)
def test_generation_creates_plan_tasks_and_dependencies(
    client: TestClient,
    role: str,
    department: str,
) -> None:
    employee_id = create_employee(client, role, department)
    template = find_template(role, department)

    response = client.post(f"/employees/{employee_id}/plans/generate")

    assert response.status_code == 201
    plan = response.json()
    assert plan["employee_id"] == employee_id
    assert plan["title"] == template.plan_title
    assert [task["position"] for task in plan["tasks"]] == list(
        range(1, len(template.tasks) + 1)
    )

    task_ids = {
        template_task.key: plan["tasks"][position]["id"]
        for position, template_task in enumerate(template.tasks)
    }
    for position, template_task in enumerate(template.tasks):
        generated_task = plan["tasks"][position]
        expected_dependency_id = (
            task_ids[template_task.depends_on]
            if template_task.depends_on is not None
            else None
        )
        assert generated_task["depends_on_task_id"] == expected_dependency_id
        assert generated_task["plan_id"] == plan["id"]


def test_generation_returns_404_for_missing_employee(client: TestClient) -> None:
    response = client.post("/employees/999/plans/generate")

    assert response.status_code == 404


def test_invalid_template_returns_safe_500_without_partial_records(
    client: TestClient,
    test_session_factory,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    employee_id = create_employee(client)
    write_template(
        tmp_path,
        make_template(
            [
                {"key": "setup", "title": "Setup", "description": "Install tools."},
                {"key": "setup", "title": "Again", "description": "Repeat setup."},
            ]
        ),
    )
    monkeypatch.setattr(plan_templates, "TEMPLATE_DIRECTORY", tmp_path)

    response = client.post(f"/employees/{employee_id}/plans/generate")

    assert response.status_code == 500
    assert response.json() == {
        "detail": "Onboarding template configuration is invalid."
    }
    with test_session_factory() as db:
        assert db.scalar(select(func.count()).select_from(OnboardingPlan)) == 0
        assert db.scalar(select(func.count()).select_from(Task)) == 0


def test_repeated_generation_creates_separate_plans(client: TestClient) -> None:
    employee_id = create_employee(client)

    first_response = client.post(f"/employees/{employee_id}/plans/generate")
    second_response = client.post(f"/employees/{employee_id}/plans/generate")

    assert first_response.status_code == 201
    assert second_response.status_code == 201
    assert first_response.json()["id"] != second_response.json()["id"]
