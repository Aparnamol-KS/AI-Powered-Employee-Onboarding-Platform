from datetime import datetime, timezone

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


def create_plan(client: TestClient) -> int:
    employee_response = client.post(
        "/employees",
        json={
            "name": "Sam Employee",
            "email": "sam@example.com",
            "department": "Engineering",
            "role": "Backend Developer",
        },
    )
    assert employee_response.status_code == 201
    employee_id = employee_response.json()["id"]

    plan_response = client.post(
        f"/employees/{employee_id}/plans",
        json={"title": "First week"},
    )
    assert plan_response.status_code == 201
    return plan_response.json()["id"]


def create_task(
    client: TestClient,
    plan_id: int,
    title: str,
    position: int,
) -> dict[str, object]:
    response = client.post(
        f"/plans/{plan_id}/tasks",
        json={"title": title, "position": position},
    )
    assert response.status_code == 201
    return response.json()


def set_prerequisite(
    test_session_factory,
    task_id: int,
    prerequisite_id: int,
) -> None:
    with test_session_factory() as db:
        task = db.get(Task, task_id)
        assert task is not None
        task.depends_on_task_id = prerequisite_id
        db.commit()


def test_create_task_uses_pending_default_and_optional_description(
    client: TestClient,
) -> None:
    plan_id = create_plan(client)

    response = client.post(
        f"/plans/{plan_id}/tasks",
        json={"title": "Install Python", "position": 1},
    )

    assert response.status_code == 201
    assert response.json()["status"] == "pending"
    assert response.json()["description"] is None


def test_create_task_with_description(client: TestClient) -> None:
    plan_id = create_plan(client)

    response = client.post(
        f"/plans/{plan_id}/tasks",
        json={
            "title": "Install Python",
            "description": "Use the approved Python version.",
            "position": 1,
        },
    )

    assert response.status_code == 201
    assert response.json()["description"] == "Use the approved Python version."


def test_create_task_returns_404_for_missing_plan(client: TestClient) -> None:
    response = client.post(
        "/plans/999/tasks",
        json={"title": "Install Python", "position": 1},
    )

    assert response.status_code == 404


def test_list_tasks_returns_empty_list_for_empty_plan(client: TestClient) -> None:
    plan_id = create_plan(client)

    response = client.get(f"/plans/{plan_id}/tasks")

    assert response.status_code == 200
    assert response.json() == []


def test_list_tasks_orders_by_position_then_id(client: TestClient) -> None:
    plan_id = create_plan(client)
    created_ids = []
    for title, position in (
        ("Later task", 2),
        ("First positioned task", 1),
        ("Second positioned task", 1),
    ):
        response = client.post(
            f"/plans/{plan_id}/tasks",
            json={"title": title, "position": position},
        )
        assert response.status_code == 201
        created_ids.append(response.json()["id"])

    response = client.get(f"/plans/{plan_id}/tasks")

    assert response.status_code == 200
    tasks = response.json()
    assert [task["position"] for task in tasks] == [1, 1, 2]
    assert [task["id"] for task in tasks] == [created_ids[1], created_ids[2], created_ids[0]]


def test_get_task(client: TestClient) -> None:
    plan_id = create_plan(client)
    create_response = client.post(
        f"/plans/{plan_id}/tasks",
        json={"title": "Install Python", "position": 1},
    )
    task_id = create_response.json()["id"]

    response = client.get(f"/tasks/{task_id}")

    assert response.status_code == 200
    assert response.json()["id"] == task_id
    assert response.json()["title"] == "Install Python"


def test_get_task_returns_404_for_missing_task(client: TestClient) -> None:
    response = client.get("/tasks/999")

    assert response.status_code == 404


@pytest.mark.parametrize("payload", [{"position": 1}, {"title": "", "position": 1}])
def test_create_task_rejects_missing_or_empty_title(
    client: TestClient,
    payload: dict[str, object],
) -> None:
    plan_id = create_plan(client)

    response = client.post(f"/plans/{plan_id}/tasks", json=payload)

    assert response.status_code == 422


def test_complete_task_sets_status_and_utc_timestamp(client: TestClient) -> None:
    plan_id = create_plan(client)
    task = create_task(client, plan_id, "Install Python", 1)
    before = datetime.now(timezone.utc)

    response = client.post(f"/tasks/{task['id']}/complete")

    after = datetime.now(timezone.utc)
    assert response.status_code == 200
    completed_task = response.json()
    assert completed_task["status"] == "completed"
    assert completed_task["completed_at"] is not None

    completed_at = datetime.fromisoformat(completed_task["completed_at"])
    if completed_at.tzinfo is not None:
        completed_at = completed_at.astimezone(timezone.utc).replace(tzinfo=None)
    assert before.replace(tzinfo=None) <= completed_at <= after.replace(tzinfo=None)


def test_completion_is_blocked_until_prerequisite_is_completed(
    client: TestClient,
    test_session_factory,
) -> None:
    plan_id = create_plan(client)
    prerequisite = create_task(client, plan_id, "Install Python", 1)
    dependent = create_task(client, plan_id, "Install project tools", 2)
    set_prerequisite(test_session_factory, dependent["id"], prerequisite["id"])

    response = client.post(f"/tasks/{dependent['id']}/complete")

    assert response.status_code == 409
    unchanged_task = client.get(f"/tasks/{dependent['id']}").json()
    assert unchanged_task["status"] == "pending"
    assert unchanged_task["completed_at"] is None


def test_completion_is_allowed_after_prerequisite_completion(
    client: TestClient,
    test_session_factory,
) -> None:
    plan_id = create_plan(client)
    prerequisite = create_task(client, plan_id, "Install Python", 1)
    dependent = create_task(client, plan_id, "Install project tools", 2)
    set_prerequisite(test_session_factory, dependent["id"], prerequisite["id"])

    prerequisite_response = client.post(f"/tasks/{prerequisite['id']}/complete")
    dependent_response = client.post(f"/tasks/{dependent['id']}/complete")

    assert prerequisite_response.status_code == 200
    assert dependent_response.status_code == 200
    assert dependent_response.json()["status"] == "completed"


def test_repeated_completion_preserves_original_timestamp(
    client: TestClient,
) -> None:
    plan_id = create_plan(client)
    task = create_task(client, plan_id, "Install Python", 1)

    first_response = client.post(f"/tasks/{task['id']}/complete")
    first_timestamp = first_response.json()["completed_at"]
    second_response = client.post(f"/tasks/{task['id']}/complete")

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert second_response.json()["completed_at"] == first_timestamp


def test_complete_missing_task_returns_404(client: TestClient) -> None:
    response = client.post("/tasks/999/complete")

    assert response.status_code == 404


def test_next_task_orders_by_position_then_id(client: TestClient) -> None:
    plan_id = create_plan(client)
    later_task = create_task(client, plan_id, "Later task", 2)
    first_position_task = create_task(client, plan_id, "First task", 1)
    second_position_task = create_task(client, plan_id, "Second task", 1)

    response = client.get(f"/plans/{plan_id}/tasks/next")

    assert response.status_code == 200
    assert response.json()["task"]["id"] == first_position_task["id"]
    assert response.json()["task"]["id"] != later_task["id"]
    assert response.json()["task"]["id"] < second_position_task["id"]


def test_completed_prerequisite_unlocks_task_for_recommendation(
    client: TestClient,
    test_session_factory,
) -> None:
    plan_id = create_plan(client)
    prerequisite = create_task(client, plan_id, "Install Python", 1)
    dependent = create_task(client, plan_id, "Install project tools", 2)
    set_prerequisite(test_session_factory, dependent["id"], prerequisite["id"])

    first_response = client.get(f"/plans/{plan_id}/tasks/next")
    assert first_response.json()["task"]["id"] == prerequisite["id"]

    client.post(f"/tasks/{prerequisite['id']}/complete")
    unlocked_response = client.get(f"/plans/{plan_id}/tasks/next")

    assert unlocked_response.status_code == 200
    assert unlocked_response.json()["task"]["id"] == dependent["id"]


def test_next_task_returns_null_when_no_task_is_available(client: TestClient) -> None:
    plan_id = create_plan(client)

    response = client.get(f"/plans/{plan_id}/tasks/next")

    assert response.status_code == 200
    assert response.json() == {"task": None}


def test_next_task_returns_null_when_plan_has_only_completed_tasks(
    client: TestClient,
) -> None:
    plan_id = create_plan(client)
    task = create_task(client, plan_id, "Install Python", 1)
    client.post(f"/tasks/{task['id']}/complete")

    response = client.get(f"/plans/{plan_id}/tasks/next")

    assert response.status_code == 200
    assert response.json() == {"task": None}


def test_next_task_returns_404_for_missing_plan(client: TestClient) -> None:
    response = client.get("/plans/999/tasks/next")

    assert response.status_code == 404
