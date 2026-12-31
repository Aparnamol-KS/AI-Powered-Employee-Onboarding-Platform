from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.dependencies.auth import get_current_user
from backend.app.main import app
from backend.app.models import ManagerAssignment, OnboardingPlan, Task, User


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
        app.dependency_overrides.pop(get_current_user, None)
        test_engine.dispose()


@pytest.fixture
def client(test_session_factory):
    with TestClient(
        app,
        headers={"Origin": "http://localhost:5173"},
    ) as test_client:
        yield test_client


def create_plan(client: TestClient) -> int:
    # previous_user = app.dependency_overrides.get(get_current_user)

    try:
        # Authenticate as admin
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=999,
            role="admin",
            employee_id=None,
        )

        # Create employee
        employee_response = client.post(
            "/employees",
            json={
                "name": "Sam Employee",
                "email": "sam@example.com",
                "department": "Engineering",
                "role": "Backend Developer",
                "experience_level": "Fresher",
            },
        )
        assert employee_response.status_code == 201
        employee_id = employee_response.json()["id"]

        # Create onboarding plan
        plan_response = client.post(
            f"/employees/{employee_id}/plans",
            json={"title": "First week"},
        )
        assert plan_response.status_code == 201
        plan_id = plan_response.json()["id"]

    finally:
        # Restore employee identity for subsequent test operations
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=1,
            role="employee",
            employee_id=employee_id,
        )

    return plan_id


def create_task(
    client: TestClient,
    plan_id: int,
    title: str,
    position: int,
) -> dict[str, object]:
    previous_user = app.dependency_overrides[get_current_user]
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=999,
        role="admin",
        employee_id=None,
    )
    try:
        response = client.post(
            f"/plans/{plan_id}/tasks",
            json={"title": title, "position": position},
        )
    finally:
        app.dependency_overrides[get_current_user] = previous_user
    assert response.status_code == 201
    return response.json()


def as_user(*, role: str, user_id: int = 1, employee_id: int | None = None) -> None:
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=user_id,
        role=role,
        employee_id=employee_id,
    )


def employee_id_for_plan(test_session_factory, plan_id: int) -> int:
    with test_session_factory() as db:
        plan = db.get(OnboardingPlan, plan_id)
        assert plan is not None
        return plan.employee_id


def create_second_employee_and_plan(client: TestClient) -> tuple[int, int]:
    previous_user = app.dependency_overrides.get(get_current_user)

    try:
        # Temporarily authenticate as admin
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=999,
            role="admin",
            employee_id=None,
        )

        # Create the second employee
        employee_response = client.post(
            "/employees",
            json={
                "name": "Taylor Other",
                "email": "taylor@example.com",
                "department": "Operations",
                "role": "Coordinator",
                "experience_level": "Fresher",
            },
        )
        assert employee_response.status_code == 201
        employee_id = employee_response.json()["id"]

        # Create the employee's onboarding plan
        plan_response = client.post(
            f"/employees/{employee_id}/plans",
            json={"title": "Other employee plan"},
        )
        assert plan_response.status_code == 201

        return employee_id, plan_response.json()["id"]

    finally:
        # Restore whoever was authenticated before this helper ran
        if previous_user is None:
            app.dependency_overrides.pop(get_current_user, None)
        else:
            app.dependency_overrides[get_current_user] = previous_user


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
    as_user(role="admin")

    response = client.post(
        f"/plans/{plan_id}/tasks",
        json={"title": "Install Python", "position": 1},
    )

    assert response.status_code == 201
    assert response.json()["status"] == "pending"
    assert response.json()["description"] is None


def test_create_task_with_description(client: TestClient) -> None:
    plan_id = create_plan(client)
    as_user(role="admin")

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
    as_user(role="admin")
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
    as_user(role="admin")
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
    assert [task["id"] for task in tasks] == [
        created_ids[1],
        created_ids[2],
        created_ids[0],
    ]


def test_get_task(client: TestClient) -> None:
    plan_id = create_plan(client)
    task = create_task(client, plan_id, "Install Python", 1)
    task_id = task["id"]

    response = client.get(f"/tasks/{task_id}")

    assert response.status_code == 200
    assert response.json()["id"] == task_id
    assert response.json()["title"] == "Install Python"


def test_get_task_returns_404_for_missing_task(client: TestClient) -> None:
    as_user(role="admin")
    response = client.get("/tasks/999")

    assert response.status_code == 404


@pytest.mark.parametrize("payload", [{"position": 1}, {"title": "", "position": 1}])
def test_create_task_rejects_missing_or_empty_title(
    client: TestClient,
    payload: dict[str, object],
) -> None:
    plan_id = create_plan(client)
    as_user(role="admin")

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
    assert response.json() == {
        "detail": "Task cannot be completed until its prerequisite is completed."
    }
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
    create_plan(client)

    response = client.post("/tasks/999/complete")

    assert response.status_code == 404


def test_admin_cannot_complete_employee_task(client: TestClient) -> None:
    plan_id = create_plan(client)
    task = create_task(client, plan_id, "Install Python", 1)

    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=2,
        role="admin",
        employee_id=None,
    )

    response = client.post(f"/tasks/{task['id']}/complete")

    assert response.status_code == 403


def test_manager_cannot_complete_employee_task(client: TestClient) -> None:
    plan_id = create_plan(client)
    task = create_task(client, plan_id, "Install Python", 1)

    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=3,
        role="manager",
        employee_id=None,
    )

    response = client.post(f"/tasks/{task['id']}/complete")

    assert response.status_code == 403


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
    as_user(role="admin")
    response = client.get("/plans/999/tasks/next")

    assert response.status_code == 404


def test_task_routes_require_authentication(client: TestClient) -> None:
    plan_id = create_plan(client)
    task = create_task(client, plan_id, "Install Python", 1)
    app.dependency_overrides.pop(get_current_user, None)

    responses = [
        client.post(
            f"/plans/{plan_id}/tasks",
            json={"title": "Another task", "position": 2},
        ),
        client.get(f"/plans/{plan_id}/tasks"),
        client.get(f"/tasks/{task['id']}"),
        client.get(f"/plans/{plan_id}/tasks/next"),
    ]

    assert [response.status_code for response in responses] == [401, 401, 401, 401]


def test_admin_can_create_and_access_any_task_resources(
    client: TestClient,
) -> None:
    first_plan_id = create_plan(client)
    _, second_plan_id = create_second_employee_and_plan(client)
    as_user(role="admin")

    created = client.post(
        f"/plans/{second_plan_id}/tasks",
        json={"title": "Admin-created task", "position": 1},
    )
    assert created.status_code == 201
    task_id = created.json()["id"]

    assert client.get(f"/plans/{first_plan_id}/tasks").status_code == 200
    assert client.get(f"/plans/{second_plan_id}/tasks").status_code == 200
    assert client.get(f"/tasks/{task_id}").status_code == 200
    assert client.get(f"/plans/{second_plan_id}/tasks/next").status_code == 200


@pytest.mark.parametrize("role", ["employee", "manager"])
def test_non_admins_cannot_create_tasks(client: TestClient, role: str) -> None:
    plan_id = create_plan(client)
    as_user(role=role, employee_id=1 if role == "employee" else None)

    response = client.post(
        f"/plans/{plan_id}/tasks",
        json={"title": "Unauthorized task", "position": 1},
    )

    assert response.status_code == 403


def test_employee_can_access_own_plan_and_task_but_not_another_employee(
    client: TestClient,
    test_session_factory,
) -> None:
    own_plan_id = create_plan(client)
    own_task = create_task(client, own_plan_id, "Own task", 1)
    other_employee_id, other_plan_id = create_second_employee_and_plan(client)
    other_task = create_task(client, other_plan_id, "Other task", 1)
    own_employee_id = employee_id_for_plan(test_session_factory, own_plan_id)
    as_user(role="employee", employee_id=own_employee_id)

    assert client.get(f"/plans/{own_plan_id}/tasks").status_code == 200
    assert client.get(f"/tasks/{own_task['id']}").status_code == 200
    assert client.get(f"/plans/{own_plan_id}/tasks/next").status_code == 200

    assert client.get(f"/plans/{other_plan_id}/tasks").status_code == 404
    assert client.get(f"/tasks/{other_task['id']}").status_code == 404
    assert client.get(f"/plans/{other_plan_id}/tasks/next").status_code == 404
    assert other_employee_id != own_employee_id

    completion = client.post(f"/tasks/{other_task['id']}/complete")
    assert completion.status_code == 404
    with test_session_factory() as db:
        assert db.get(Task, other_task["id"]).status == "pending"


def test_manager_can_access_only_assigned_employee_resources(
    client: TestClient,
    test_session_factory,
) -> None:
    assigned_plan_id = create_plan(client)
    assigned_task = create_task(client, assigned_plan_id, "Assigned task", 1)
    _, unassigned_plan_id = create_second_employee_and_plan(client)
    unassigned_task = create_task(client, unassigned_plan_id, "Unassigned task", 1)
    assigned_employee_id = employee_id_for_plan(test_session_factory, assigned_plan_id)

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

    assert client.get(f"/plans/{assigned_plan_id}/tasks").status_code == 200
    assert client.get(f"/tasks/{assigned_task['id']}").status_code == 200
    assert client.get(f"/plans/{assigned_plan_id}/tasks/next").status_code == 200

    assert client.get(f"/plans/{unassigned_plan_id}/tasks").status_code == 404
    assert client.get(f"/tasks/{unassigned_task['id']}").status_code == 404
    assert client.get(f"/plans/{unassigned_plan_id}/tasks/next").status_code == 404
