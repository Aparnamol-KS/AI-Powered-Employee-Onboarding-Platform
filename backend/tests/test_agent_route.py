from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import backend.app.routes.agent as agent_route
from backend.app import database
from backend.app.database import Base, get_db
from backend.app.dependencies.auth import SESSION_COOKIE_NAME
from backend.app.main import app
from backend.app.models import Employee, User
from backend.app.routes.knowledge import (
    get_answer_generation_service,
    get_vector_store,
)
from backend.app.services.session_service import create_session

TRUSTED_ORIGIN = "http://testserver"


class FakeVectorStore:
    pass


class FakeAnswerGenerationService:
    pass


@pytest.fixture
def agent_api_context(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, sessionmaker[Session]]]:
    monkeypatch.setenv("TRUSTED_FRONTEND_ORIGINS", TRUSTED_ORIGIN)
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
    test_session_factory = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
    )
    previous_overrides = app.dependency_overrides.copy()

    def override_get_db() -> Iterator[Session]:
        db = test_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_vector_store] = lambda: FakeVectorStore()
    app.dependency_overrides[get_answer_generation_service] = (
        lambda: FakeAnswerGenerationService()
    )
    try:
        with TestClient(app) as client:
            yield client, test_session_factory
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        test_engine.dispose()


def create_authenticated_user(
    session_factory: sessionmaker[Session],
    *,
    role: str = "employee",
    linked_employee: bool = True,
    employee_active: bool = True,
) -> tuple[str, int | None]:
    with session_factory() as db:
        employee_id = None
        if linked_employee:
            employee = Employee(
                name="Test Employee",
                email="agent-employee@example.test",
                department="Engineering",
                role="Backend Developer",
                is_active=employee_active,
            )
            db.add(employee)
            db.flush()
            employee_id = employee.id

        user = User(
            email="agent-user@example.test",
            password_hash="test-only-hash",
            role=role,
            employee_id=employee_id,
            is_active=True,
        )
        db.add(user)
        db.flush()
        token = create_session(db, user)
        db.commit()
        return token, employee_id


def post_chat(client: TestClient, message: str, token: str) -> object:
    return client.post(
        "/agent/chat",
        headers={"Origin": TRUSTED_ORIGIN},
        cookies={SESSION_COOKIE_NAME: token},
        json={"message": message},
    )


def test_unauthenticated_request_returns_401(
    agent_api_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = agent_api_context

    response = client.post(
        "/agent/chat",
        headers={"Origin": TRUSTED_ORIGIN},
        json={"message": "What should I do next?"},
    )

    assert response.status_code == 401


def test_non_employee_user_is_forbidden(
    agent_api_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = agent_api_context
    token, _ = create_authenticated_user(session_factory, role="manager")

    response = post_chat(client, "What should I do next?", token)

    assert response.status_code == 403


def test_employee_without_linked_employee_is_forbidden(
    agent_api_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = agent_api_context
    token, _ = create_authenticated_user(session_factory, linked_employee=False)

    response = post_chat(client, "What should I do next?", token)

    assert response.status_code == 403


def test_inactive_employee_is_forbidden(
    agent_api_context: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, session_factory = agent_api_context
    token, _ = create_authenticated_user(session_factory, employee_active=False)

    response = post_chat(client, "What should I do next?", token)

    assert response.status_code == 403


def test_success_uses_authenticated_employee_id(
    agent_api_context: tuple[TestClient, sessionmaker[Session]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_factory = agent_api_context
    token, employee_id = create_authenticated_user(session_factory)
    captured: dict[str, object] = {}

    class FakeGraph:
        def invoke(self, state: dict[str, object]) -> dict[str, object]:
            captured["state"] = state
            return {"messages": [AIMessage(content="Your next task is Python setup.")]}

    def fake_create_graph(**kwargs):
        captured.update(kwargs)
        return FakeGraph()

    monkeypatch.setattr(agent_route, "create_employee_agent_graph", fake_create_graph)

    response = post_chat(client, "What should I do next?", token)

    assert response.status_code == 200
    assert response.json() == {"response": "Your next task is Python setup."}
    assert captured["employee_id"] == employee_id
    assert captured["session_factory"] is database.SessionLocal
    assert captured["state"]["messages"][0].content == "What should I do next?"


def test_request_cannot_override_employee_id(
    agent_api_context: tuple[TestClient, sessionmaker[Session]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_factory = agent_api_context
    token, _ = create_authenticated_user(session_factory)
    graph_calls: list[bool] = []
    monkeypatch.setattr(
        agent_route,
        "create_employee_agent_graph",
        lambda **kwargs: graph_calls.append(True),
    )

    response = client.post(
        "/agent/chat",
        headers={"Origin": TRUSTED_ORIGIN},
        cookies={SESSION_COOKIE_NAME: token},
        json={"message": "What should I do?", "employee_id": 9876},
    )

    assert response.status_code == 422
    assert graph_calls == []


def test_agent_failure_returns_safe_error(
    agent_api_context: tuple[TestClient, sessionmaker[Session]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_factory = agent_api_context
    token, _ = create_authenticated_user(session_factory)

    class FailedGraph:
        def invoke(self, state: dict[str, object]) -> None:
            raise RuntimeError("private upstream detail and fake key")

    monkeypatch.setattr(
        agent_route,
        "create_employee_agent_graph",
        lambda **kwargs: FailedGraph(),
    )

    response = post_chat(client, "What should I do next?", token)

    assert response.status_code == 502
    assert response.json() == {
        "detail": "The onboarding assistant could not complete the request."
    }
    assert "private upstream detail" not in response.text
    assert "fake key" not in response.text
