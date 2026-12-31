import logging
from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session as OrmSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.app.routes.knowledge as knowledge_route
from backend.app.database import Base, get_db
from backend.app.dependencies import coworker_budget
from backend.app.dependencies.auth import get_current_user
from backend.app.main import app
from backend.app.models import Employee
from backend.app.models.company_document import KnowledgeIndexGeneration
from backend.app.routes.knowledge import (
    get_answer_generation_service,
    get_vector_store,
)
from backend.app.schemas.knowledge import MAX_QUESTION_LENGTH
from backend.app.services.answer_generation import (
    AnswerGenerationError,
    AnswerSource,
    GeneratedAnswer,
    MissingGroqAPIKeyError,
)
from backend.app.services.document_chunker import DocumentChunk
from backend.app.services.knowledge_retrieval import TOP_K
from backend.app.services.vector_store import SearchResult, VectorStoreError


def make_result() -> SearchResult:
    return SearchResult(
        chunk=DocumentChunk(
            text="A teammate must approve the pull request.",
            source_path="code_review.md",
            document_name="code_review.md",
            page_number=None,
            chunk_index=2,
        ),
        score=0.91,
    )


class FakeVectorStore:
    def __init__(self, results: list[SearchResult] | None = None) -> None:
        self.results = results if results is not None else [make_result()]
        self.questions: list[str] = []
        self.top_ks: list[int] = []
        self.error: Exception | None = None

    def open_snapshot(self, snapshot_name: str):
        assert snapshot_name == "snapshot-test"
        return self

    def search(self, query: str, top_k: int = 5, *, allowed_source_paths: set[str]) -> list[SearchResult]:
        self.questions.append(query)
        self.top_ks.append(top_k)
        if self.error is not None:
            raise self.error
        return self.results


class FakeAnswerGenerationService:
    def __init__(self) -> None:
        self.results: list[list[SearchResult]] = []
        self.questions: list[str] = []
        self.answer = GeneratedAnswer(
            answer="A teammate must approve the pull request.",
            status="answered",
            sources=[AnswerSource("code_review.md", None, 2)],
        )
        self.error: Exception | None = None

    def generate_answer(
        self,
        question: str,
        search_results: list[SearchResult],
    ) -> GeneratedAnswer:
        self.questions.append(question)
        self.results.append(search_results)
        if self.error is not None:
            raise self.error
        return self.answer


def set_current_user_role(role: str) -> None:
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1,
        role=role,
        employee_id=1 if role == "employee" else None,
    )


@pytest.fixture
def api_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[
    tuple[TestClient, FakeVectorStore, FakeAnswerGenerationService]
]:
    monkeypatch.setattr(coworker_budget, "rate_limiter", coworker_budget.CoworkerRateLimiter())
    vector_store = FakeVectorStore()
    answer_service = FakeAnswerGenerationService()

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

    with test_session_factory() as db:
        db.add(Employee(
            id=1,
            name="Test Employee",
            email="knowledge-employee@example.test",
            department="Engineering",
            role="Developer",
            is_active=True,
        ))
        db.add(KnowledgeIndexGeneration(id=1, snapshot_name="snapshot-test"))
        db.commit()

    previous_overrides = app.dependency_overrides.copy()

    def override_get_db() -> Iterator[OrmSession]:
        db = test_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_vector_store] = lambda: vector_store
    app.dependency_overrides[get_answer_generation_service] = lambda: answer_service
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1,
        role="employee",
        employee_id=1,
    )

    try:
        with TestClient(app) as client:
            yield client, vector_store, answer_service
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        test_engine.dispose()


def test_ask_returns_answer_and_preserves_citation_metadata(
    api_client: tuple[TestClient, FakeVectorStore, FakeAnswerGenerationService],
) -> None:
    client, vector_store, answer_service = api_client
    results = vector_store.results

    response = client.post(
        "/knowledge/ask",
        json={"question": "What is the code review policy?"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "answer": "A teammate must approve the pull request.",
        "status": "answered",
        "sources": [
            {"document_name": "code_review.md", "page_number": None, "chunk_index": 2}
        ],
    }
    assert set(response.json()) == {"answer", "status", "sources"}
    assert vector_store.questions == ["What is the code review policy?"]
    assert vector_store.top_ks == [TOP_K]
    assert answer_service.questions == ["What is the code review policy?"]
    assert answer_service.results[0] == results
    assert "source_path" not in response.text


@pytest.mark.parametrize("role", ["employee", "manager", "admin"])
def test_all_supported_roles_can_ask_knowledge(
    api_client: tuple[TestClient, FakeVectorStore, FakeAnswerGenerationService],
    role: str,
) -> None:
    client, _, _ = api_client
    set_current_user_role(role)

    response = client.post(
        "/knowledge/ask",
        json={"question": "What is the code review policy?"},
    )

    assert response.status_code == 200


def test_authenticated_user_without_supported_role_is_forbidden(
    api_client: tuple[TestClient, FakeVectorStore, FakeAnswerGenerationService],
) -> None:
    client, vector_store, answer_service = api_client
    set_current_user_role("auditor")

    response = client.post(
        "/knowledge/ask",
        json={"question": "What is the code review policy?"},
    )

    assert response.status_code == 403
    assert vector_store.questions == []
    assert answer_service.questions == []


def test_ask_requires_authentication(
    api_client: tuple[TestClient, FakeVectorStore, FakeAnswerGenerationService],
) -> None:
    client, vector_store, answer_service = api_client
    app.dependency_overrides.pop(get_current_user, None)

    response = client.post(
        "/knowledge/ask",
        json={"question": "What is the code review policy?"},
    )

    assert response.status_code == 401, response.text
    assert vector_store.questions == []
    assert answer_service.questions == []


def test_ask_returns_insufficient_context_without_sources(
    api_client: tuple[TestClient, FakeVectorStore, FakeAnswerGenerationService],
) -> None:
    client, _, answer_service = api_client
    answer_service.answer = GeneratedAnswer(
        answer="The available documents do not contain enough information to answer this question.",
        status="insufficient_context",
        sources=[],
    )

    response = client.post("/knowledge/ask", json={"question": "Unsupported question?"})

    assert response.status_code == 200
    assert response.json()["status"] == "insufficient_context"
    assert response.json()["sources"] == []


@pytest.mark.parametrize("question", ["", "   ", "x" * (MAX_QUESTION_LENGTH + 1)])
def test_ask_rejects_empty_whitespace_and_overlong_questions(
    api_client: tuple[TestClient, FakeVectorStore, FakeAnswerGenerationService],
    question: str,
) -> None:
    client, vector_store, answer_service = api_client

    response = client.post("/knowledge/ask", json={"question": question})

    assert response.status_code == 422
    assert vector_store.questions == []
    assert answer_service.questions == []


def test_missing_vector_index_returns_safe_service_error(
    api_client: tuple[TestClient, FakeVectorStore, FakeAnswerGenerationService],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class MissingIndexStore:
        def open_snapshot(self, snapshot_name: str):
            raise VectorStoreError("private index path or details")

    client, _, _ = api_client
    app.dependency_overrides.pop(get_vector_store)
    monkeypatch.setattr(knowledge_route, "VectorStore", MissingIndexStore)
    get_vector_store.cache_clear()
    try:
        response = client.post(
            "/knowledge/ask", json={"question": "A valid question?"}
        )
    finally:
        get_vector_store.cache_clear()

    assert response.status_code == 503
    assert response.json() == {"detail": "The knowledge index is unavailable."}
    assert "private" not in response.text


def test_vector_store_handle_is_cached_without_loading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class LoadableStore:
        def __init__(self) -> None:
            self.load_calls = 0

        def load(self) -> None:
            self.load_calls += 1

    instances: list[LoadableStore] = []

    def create_store() -> LoadableStore:
        store = LoadableStore()
        instances.append(store)
        return store

    monkeypatch.setattr(knowledge_route, "VectorStore", create_store)
    get_vector_store.cache_clear()
    try:
        first = get_vector_store()
        second = get_vector_store()
    finally:
        get_vector_store.cache_clear()

    assert first is second
    assert len(instances) == 1
    assert instances[0].load_calls == 0


def test_retrieval_failure_returns_safe_error_and_skips_answer_generation(
    api_client: tuple[TestClient, FakeVectorStore, FakeAnswerGenerationService],
) -> None:
    client, vector_store, answer_service = api_client
    vector_store.error = VectorStoreError("internal retrieval detail")

    response = client.post("/knowledge/ask", json={"question": "A valid question?"})

    assert response.status_code == 503
    assert response.json() == {"detail": "Knowledge retrieval is unavailable."}
    assert answer_service.questions == []
    assert "internal retrieval detail" not in response.text


def test_answer_generation_failure_returns_safe_upstream_error(
    api_client: tuple[TestClient, FakeVectorStore, FakeAnswerGenerationService],
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, _, answer_service = api_client
    try:
        raise RuntimeError("mock upstream transport failure")
    except RuntimeError as cause:
        answer_service.error = AnswerGenerationError("The Groq API request failed.")
        answer_service.error.__cause__ = cause

    caplog.set_level(logging.ERROR, logger=knowledge_route.__name__)

    response = client.post("/knowledge/ask", json={"question": "A valid question?"})

    assert response.status_code == 502
    assert response.json() == {"detail": "Answer generation failed."}
    assert "Knowledge answer generation failed." in caplog.text
    assert "mock upstream transport failure" in caplog.text
    assert any(record.exc_info for record in caplog.records)
    assert "A valid question?" not in caplog.text
    assert "A teammate must approve the pull request." not in caplog.text


def test_unexpected_answer_generation_error_is_logged_and_safe(
    api_client: tuple[TestClient, FakeVectorStore, FakeAnswerGenerationService],
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, _, answer_service = api_client
    answer_service.error = RuntimeError("unexpected internal failure")
    caplog.set_level(logging.ERROR, logger=knowledge_route.__name__)

    response = client.post("/knowledge/ask", json={"question": "A valid question?"})

    assert response.status_code == 500
    assert response.json() == {"detail": "The knowledge assistant request failed."}
    assert (
        "Unexpected Knowledge Assistant failure during answer generation."
        in caplog.text
    )
    assert "unexpected internal failure" in caplog.text
    assert "A valid question?" not in caplog.text
    assert "A teammate must approve the pull request." not in caplog.text


def test_missing_groq_configuration_returns_service_unavailable(
    api_client: tuple[TestClient, FakeVectorStore, FakeAnswerGenerationService],
) -> None:
    client, _, answer_service = api_client
    answer_service.error = MissingGroqAPIKeyError("GROQ_API_KEY is not configured.")

    response = client.post("/knowledge/ask", json={"question": "A valid question?"})

    assert response.status_code == 503
    assert response.json() == {"detail": "Answer generation is not configured."}


def test_response_schema_validates_answer_generation_fields(
    api_client: tuple[TestClient, FakeVectorStore, FakeAnswerGenerationService],
) -> None:
    client, _, answer_service = api_client
    answer_service.answer = GeneratedAnswer(
        answer="See page 4.",
        status="answered",
        sources=[AnswerSource("handbook.pdf", 4, 1)],
    )

    response = client.post("/knowledge/ask", json={"question": "Question?"})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["sources"] == [
        {"document_name": "handbook.pdf", "page_number": 4, "chunk_index": 1}
    ]
