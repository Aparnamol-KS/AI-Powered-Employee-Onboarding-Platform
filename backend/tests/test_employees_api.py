from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import pytest

from backend.app.database import Base, get_db
from backend.app.dependencies.auth import get_current_user
from backend.app.main import app
from backend.app.models import ManagerAssignment, User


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
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_create_employee(client: TestClient) -> None:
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
    employee = response.json()
    assert employee["id"] == 1
    assert employee["name"] == "Sam Employee"
    assert employee["email"] == "sam@example.com"
    assert employee["department"] == "Engineering"
    assert employee["role"] == "Backend Developer"
    assert employee["is_active"] is True
    assert employee["created_at"]


def test_list_employees(client: TestClient) -> None:
    client.post(
        "/employees",
        json={
            "name": "Sam Employee",
            "email": "sam@example.com",
            "department": "Engineering",
            "role": "Backend Developer",
        },
    )
    client.post(
        "/employees",
        json={
            "name": "Taylor Employee",
            "email": "taylor@example.com",
            "department": "People",
            "role": "HR Specialist",
        },
    )

    response = client.get("/employees")

    assert response.status_code == 200
    assert [employee["email"] for employee in response.json()] == [
        "sam@example.com",
        "taylor@example.com",
    ]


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
        },
    )
    list_response = client.get("/employees")

    assert create_response.status_code == 401
    assert list_response.status_code == 401
