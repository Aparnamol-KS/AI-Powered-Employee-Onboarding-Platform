import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.main import app
from backend.app.models import Task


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

    def override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestSessionLocal
    finally:
        app.dependency_overrides.pop(get_db, None)
        test_engine.dispose()


@pytest.fixture
def client(test_session_factory):
    with TestClient(app) as test_client:
        yield test_client


def create_employee(client: TestClient) -> int:
    response = client.post(
        "/employees",
        json={
            "name": "Sam Employee",
            "email": "sam@example.com",
            "department": "Engineering",
            "role": "Backend Developer",
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_create_onboarding_plan(client: TestClient) -> None:
    employee_id = create_employee(client)

    response = client.post(
        f"/employees/{employee_id}/plans",
        json={"title": "First week"},
    )

    assert response.status_code == 201
    assert response.json()["employee_id"] == employee_id
    assert response.json()["title"] == "First week"
    assert response.json()["created_at"]


def test_employee_can_have_multiple_plans(client: TestClient) -> None:
    employee_id = create_employee(client)

    first_response = client.post(
        f"/employees/{employee_id}/plans",
        json={"title": "First week"},
    )
    second_response = client.post(
        f"/employees/{employee_id}/plans",
        json={"title": "First month"},
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 201
    assert first_response.json()["id"] != second_response.json()["id"]


def test_list_plans_returns_empty_list_for_employee_without_plans(
    client: TestClient,
) -> None:
    employee_id = create_employee(client)

    response = client.get(f"/employees/{employee_id}/plans")

    assert response.status_code == 200
    assert response.json() == []


def test_list_employee_plans(client: TestClient) -> None:
    employee_id = create_employee(client)
    client.post(f"/employees/{employee_id}/plans", json={"title": "First week"})
    client.post(f"/employees/{employee_id}/plans", json={"title": "First month"})

    response = client.get(f"/employees/{employee_id}/plans")

    assert response.status_code == 200
    assert [plan["title"] for plan in response.json()] == [
        "First week",
        "First month",
    ]


def test_get_plan_includes_tasks_ordered_by_position(
    client: TestClient,
    test_session_factory,
) -> None:
    employee_id = create_employee(client)
    plan_response = client.post(
        f"/employees/{employee_id}/plans",
        json={"title": "First week"},
    )
    plan_id = plan_response.json()["id"]

    with test_session_factory() as db:
        db.add_all(
            [
                Task(plan_id=plan_id, title="Second task", position=2),
                Task(plan_id=plan_id, title="First task", position=1),
            ]
        )
        db.commit()

    response = client.get(f"/plans/{plan_id}")

    assert response.status_code == 200
    plan = response.json()
    assert plan["id"] == plan_id
    assert [task["position"] for task in plan["tasks"]] == [1, 2]
    assert [task["title"] for task in plan["tasks"]] == [
        "First task",
        "Second task",
    ]


@pytest.mark.parametrize("method", ["post", "get"])
def test_employee_plan_routes_return_404_for_missing_employee(
    client: TestClient,
    method: str,
) -> None:
    path = "/employees/999/plans"
    if method == "post":
        response = client.post(path, json={"title": "First week"})
    else:
        response = client.get(path)

    assert response.status_code == 404


def test_get_plan_returns_404_for_missing_plan(client: TestClient) -> None:
    response = client.get("/plans/999")

    assert response.status_code == 404


@pytest.mark.parametrize("payload", [{}, {"title": ""}])
def test_create_plan_rejects_missing_or_empty_title(
    client: TestClient,
    payload: dict[str, str],
) -> None:
    employee_id = create_employee(client)

    response = client.post(f"/employees/{employee_id}/plans", json=payload)

    assert response.status_code == 422
