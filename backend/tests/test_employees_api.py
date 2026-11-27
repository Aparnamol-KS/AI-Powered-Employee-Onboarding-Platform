from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import pytest

from backend.app.database import Base, get_db
from backend.app.main import app


@pytest.fixture
def client():
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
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
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        test_engine.dispose()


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
