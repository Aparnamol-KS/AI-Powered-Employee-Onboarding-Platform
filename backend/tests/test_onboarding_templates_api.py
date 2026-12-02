from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.dependencies.auth import get_current_user
from backend.app.main import app
from backend.app.models import OnboardingTemplate
from backend.app.services.onboarding_template_service import seed_onboarding_templates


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
    test_session_local = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
    )
    with test_session_local.begin() as db:
        seed_onboarding_templates(db)

    previous_overrides = app.dependency_overrides.copy()

    def override_get_db():
        db = test_session_local()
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
        yield test_session_local
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        test_engine.dispose()


@pytest.fixture
def client(test_session_factory):
    with TestClient(app) as test_client:
        yield test_client


def test_admin_can_list_five_active_templates(client: TestClient) -> None:
    response = client.get("/onboarding-templates")

    assert response.status_code == 200
    templates = response.json()
    assert len(templates) == 5
    assert {
        (template["name"], template["department"], template["role"])
        for template in templates
    } == {
        ("Backend Developer Onboarding", "Engineering", "Backend Developer"),
        ("Frontend Developer Onboarding", "Engineering", "Frontend Developer"),
        ("AI/ML Engineer Onboarding", "AI & Data", "AI/ML Engineer"),
        ("Data Analyst Onboarding", "AI & Data", "Data Analyst"),
        ("DevOps Engineer Onboarding", "Infrastructure", "DevOps Engineer"),
    }
    assert all(template["is_active"] is True for template in templates)


def test_admin_can_retrieve_template_details_with_ordered_dependencies(
    client: TestClient,
) -> None:
    template = next(
        item
        for item in client.get("/onboarding-templates").json()
        if item["code"] == "backend-developer"
    )

    response = client.get(f"/onboarding-templates/{template['id']}")

    assert response.status_code == 200
    tasks = response.json()["tasks"]
    assert [task["position"] for task in tasks] == list(range(1, len(tasks) + 1))
    task_ids = {task["id"] for task in tasks}
    assert all(
        task["depends_on_task_id"] is None
        or task["depends_on_task_id"] in task_ids
        for task in tasks
    )


def test_template_endpoints_require_admin(client: TestClient) -> None:
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=2,
        role="employee",
        employee_id=1,
    )

    list_response = client.get("/onboarding-templates")
    detail_response = client.get("/onboarding-templates/1")

    assert list_response.status_code == 403
    assert detail_response.status_code == 403


def test_template_endpoints_require_authentication(client: TestClient) -> None:
    app.dependency_overrides.pop(get_current_user, None)

    list_response = client.get("/onboarding-templates")
    detail_response = client.get("/onboarding-templates/1")

    assert list_response.status_code == 401
    assert detail_response.status_code == 401


def test_template_detail_hides_inactive_templates_and_missing_ids(
    client: TestClient,
    test_session_factory,
) -> None:
    with test_session_factory.begin() as db:
        template = db.query(OnboardingTemplate).filter_by(code="backend-developer").one()
        template_id = template.id
        template.is_active = False

    assert client.get(f"/onboarding-templates/{template_id}").status_code == 404
    assert client.get("/onboarding-templates/99999").status_code == 404
    assert len(client.get("/onboarding-templates").json()) == 4
