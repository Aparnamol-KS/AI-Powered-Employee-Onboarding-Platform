import pytest
from types import SimpleNamespace
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.dependencies.auth import get_current_user
from backend.app.main import app
from backend.app.models import ManagerAssignment, Task, User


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
    with TestClient(app) as test_client:
        yield test_client


def create_employee(
    client: TestClient,
    *,
    name: str = "Sam Employee",
    email: str = "sam@example.com",
) -> int:
    response = client.post(
        "/employees",
        json={
            "name": name,
            "email": email,
            "department": "Engineering",
            "role": "Backend Developer",
            "experience_level": "Fresher",
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def as_user(*, role: str, user_id: int = 1, employee_id: int | None = None) -> None:
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=user_id,
        role=role,
        employee_id=employee_id,
    )


def test_create_onboarding_plan(client: TestClient) -> None:
    employee_id = create_employee(client)

    response = client.post(
        f"/employees/{employee_id}/plans",
        json={"title": "First week"},
    )

    assert response.status_code == 201
    assert response.json()["employee_id"] == employee_id
    assert response.json()["title"] == "First week"
    assert response.json()["template_id"] is None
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
    assert first_response.json()["template_id"] is None
    assert second_response.json()["template_id"] is None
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


def test_employee_can_list_and_retrieve_only_their_own_plans(
    client: TestClient,
) -> None:
    own_employee_id = create_employee(client)
    own_plan = client.post(
        f"/employees/{own_employee_id}/plans",
        json={"title": "Own plan"},
    ).json()
    other_employee_id = create_employee(
        client,
        name="Alex Other",
        email="alex@example.com",
    )
    other_plan = client.post(
        f"/employees/{other_employee_id}/plans",
        json={"title": "Other plan"},
    ).json()
    as_user(role="employee", employee_id=own_employee_id)

    own_list = client.get(f"/employees/{own_employee_id}/plans")
    assert own_list.status_code == 200
    assert [plan["id"] for plan in own_list.json()] == [own_plan["id"]]
    assert client.get(f"/employees/{other_employee_id}/plans").status_code == 404
    assert client.get(f"/plans/{own_plan['id']}").status_code == 200
    assert client.get(f"/plans/{other_plan['id']}").status_code == 404


def test_manager_can_access_plans_only_for_assigned_employees(
    client: TestClient,
    test_session_factory,
) -> None:
    assigned_employee_id = create_employee(client)
    assigned_plan = client.post(
        f"/employees/{assigned_employee_id}/plans",
        json={"title": "Assigned plan"},
    ).json()
    unassigned_employee_id = create_employee(
        client,
        name="Alex Other",
        email="alex@example.com",
    )
    unassigned_plan = client.post(
        f"/employees/{unassigned_employee_id}/plans",
        json={"title": "Unassigned plan"},
    ).json()

    with test_session_factory() as db:
        manager = User(
            email="plans-manager@example.com",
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

    assigned_list = client.get(f"/employees/{assigned_employee_id}/plans")
    assert assigned_list.status_code == 200
    assert [plan["id"] for plan in assigned_list.json()] == [assigned_plan["id"]]
    assert client.get(f"/employees/{unassigned_employee_id}/plans").status_code == 404
    assert client.get(f"/plans/{assigned_plan['id']}").status_code == 200
    assert client.get(f"/plans/{unassigned_plan['id']}").status_code == 404


def test_admin_can_access_plans_for_any_employee(client: TestClient) -> None:
    first_employee_id = create_employee(client)
    first_plan = client.post(
        f"/employees/{first_employee_id}/plans",
        json={"title": "First plan"},
    ).json()
    second_employee_id = create_employee(
        client,
        name="Alex Other",
        email="alex@example.com",
    )
    second_plan = client.post(
        f"/employees/{second_employee_id}/plans",
        json={"title": "Second plan"},
    ).json()

    assert client.get(f"/employees/{first_employee_id}/plans").status_code == 200
    assert client.get(f"/employees/{second_employee_id}/plans").status_code == 200
    assert client.get(f"/plans/{first_plan['id']}").status_code == 200
    assert client.get(f"/plans/{second_plan['id']}").status_code == 200


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("post", "/employees/1/plans", {"title": "New plan"}),
        ("post", "/employees/1/plans/generate", None),
    ],
)
@pytest.mark.parametrize("role", ["employee", "manager"])
def test_non_admins_cannot_create_or_generate_plans(
    client: TestClient,
    method: str,
    path: str,
    payload: dict[str, str] | None,
    role: str,
) -> None:
    create_employee(client)
    as_user(role=role, employee_id=1 if role == "employee" else None)
    response = (
        getattr(client, method)(path, json=payload)
        if payload
        else getattr(client, method)(path)
    )
    assert response.status_code == 403


def test_plan_endpoints_require_authentication(client: TestClient) -> None:
    employee_id = create_employee(client)
    plan = client.post(
        f"/employees/{employee_id}/plans",
        json={"title": "Existing plan"},
    ).json()
    app.dependency_overrides.pop(get_current_user, None)

    responses = [
        client.post(
            f"/employees/{employee_id}/plans",
            json={"title": "New plan"},
        ),
        client.post(f"/employees/{employee_id}/plans/generate"),
        client.get(f"/employees/{employee_id}/plans"),
        client.get(f"/plans/{plan['id']}"),
    ]
    assert [response.status_code for response in responses] == [401, 401, 401, 401]


def test_unauthorized_employee_plan_ids_return_404(client: TestClient) -> None:
    first_employee_id = create_employee(client)
    second_employee_id = create_employee(
        client,
        name="Alex Other",
        email="alex@example.com",
    )
    as_user(role="employee", employee_id=first_employee_id)

    response = client.get(f"/employees/{second_employee_id}/plans")
    assert response.status_code == 404
