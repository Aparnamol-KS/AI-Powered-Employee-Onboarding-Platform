import json
from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.dependencies.auth import get_current_user
from backend.app.main import app
from backend.app.models import Employee, OnboardingPlan, Task
import backend.app.routes.ai_plan_drafts as ai_plan_draft_route
from backend.app.routes.ai_plan_drafts import get_ai_plan_generation_service
from backend.app.schemas.ai_plan_draft import OnboardingPlanDraft
from backend.app.services.ai_plan_generation import (
    AIPlanGenerationService,
    PlanDraftGenerationError,
    build_employee_plan_context,
    build_plan_retrieval_query,
)
from backend.app.services.document_chunker import DocumentChunk
from backend.app.services.vector_store import SearchResult

TRUSTED_ORIGIN = "http://testserver"


def make_search_result() -> SearchResult:
    return SearchResult(
        chunk=DocumentChunk(
            text="Use the approved Python environment setup guide for development.",
            source_path="private/company/python_setup.md",
            document_name="python_setup.md",
            page_number=None,
            chunk_index=2,
        ),
        score=0.87,
    )


class FakeVectorStore:
    def __init__(self, results: list[SearchResult] | None = None) -> None:
        self.results = results if results is not None else [make_search_result()]
        self.queries: list[str] = []
        self.top_ks: list[int] = []
        self.error: Exception | None = None

    def search(self, query: str, top_k: int = 5, *, allowed_source_paths=None) -> list[SearchResult]:
        self.queries.append(query)
        self.top_ks.append(top_k)
        if self.error is not None:
            raise self.error
        return self.results


class FakeModel:
    def __init__(self, content: str) -> None:
        self.content = content
        self.messages: list[dict[str, str]] = []
        self.bind_arguments: dict[str, object] = {}

    def bind(self, **kwargs):
        self.bind_arguments = kwargs
        return self

    def invoke(self, messages: list[dict[str, str]]):
        self.messages = messages
        return SimpleNamespace(content=self.content)


def valid_model_output() -> str:
    return json.dumps(
        {
            "title": "Backend Developer Onboarding",
            "tasks": [
                {
                    "key": "review_setup",
                    "title": "Review the development setup guide",
                    "description": "Read the approved Python environment setup guide.",
                    "position": 1,
                    "depends_on": None,
                },
                {
                    "key": "configure_environment",
                    "title": "Configure the local environment",
                    "description": "Set up the local development tools for the role.",
                    "position": 2,
                    "depends_on": "review_setup",
                },
            ],
            "source_ids": ["D1"],
        }
    )


@pytest.fixture
def ai_plan_api_context(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, sessionmaker[Session], FakeVectorStore, FakeModel]]:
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
    vector_store = FakeVectorStore()
    model = FakeModel(valid_model_output())
    service = AIPlanGenerationService(model=model)
    previous_overrides = app.dependency_overrides.copy()
    monkeypatch.setattr(ai_plan_draft_route, "get_vector_store", lambda: vector_store)
    monkeypatch.setattr(ai_plan_draft_route, "load_published_store", lambda db, store: store)

    def override_get_db() -> Iterator[Session]:
        db = test_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=20,
        role="admin",
        employee_id=None,
    )
    app.dependency_overrides[get_ai_plan_generation_service] = lambda: service
    try:
        with TestClient(app) as client:
            yield client, test_session_factory, vector_store, model
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        test_engine.dispose()


def create_employee(session_factory: sessionmaker[Session]) -> int:
    with session_factory.begin() as db:
        employee = Employee(
            name="Private Employee Name",
            email="private.employee@example.test",
            department="Engineering",
            role="Backend Developer",
            experience_level="1-3 years",
            previous_experience="Built internal APIs",
            technical_skills=["Python", "SQL"],
            technology_stack=["FastAPI", "PostgreSQL"],
        )
        db.add(employee)
        db.flush()
        return employee.id


def test_employee_context_contains_only_approved_profile_fields() -> None:
    employee = Employee(
        id=999,
        name="Do Not Send Name",
        email="do.not.send@example.test",
        department="Engineering",
        role="Backend Developer",
        experience_level="1-3 years",
        previous_experience="Built APIs",
        technical_skills=["Python"],
        technology_stack=["FastAPI"],
    )

    context = build_employee_plan_context(employee)

    assert context == {
        "role": "Backend Developer",
        "department": "Engineering",
        "experience_level": "1-3 years",
        "previous_experience": "Built APIs",
        "technical_skills": ["Python"],
        "technology_stack": ["FastAPI"],
    }


def test_retrieval_query_uses_role_department_skills_and_stack() -> None:
    query = build_plan_retrieval_query(
        {
            "role": "Backend Developer",
            "department": "Engineering",
            "technical_skills": ["Python", "SQL"],
            "technology_stack": ["FastAPI", "PostgreSQL"],
        }
    )

    assert "Backend Developer" in query
    assert "Engineering" in query
    assert "Python, SQL" in query
    assert "FastAPI, PostgreSQL" in query


def test_draft_generation_returns_valid_plan_and_referenced_source() -> None:
    employee = Employee(
        name="Private Name",
        email="private@example.test",
        department="Engineering",
        role="Backend Developer",
        experience_level="Fresher",
    )
    vector_store = FakeVectorStore()
    model = FakeModel(valid_model_output())
    service = AIPlanGenerationService(model=model)

    draft = service.generate_draft(employee, vector_store)

    assert draft.title == "Backend Developer Onboarding"
    assert [task.position for task in draft.tasks] == [1, 2]
    assert draft.tasks[1].depends_on == "review_setup"
    assert [source.source_id for source in draft.sources] == ["D1"]
    assert draft.sources[0].document_name == "python_setup.md"
    assert draft.sources[0].chunk_index == 2
    assert vector_store.top_ks == [5]
    assert model.bind_arguments == {"response_format": {"type": "json_object"}}

    user_message = json.loads(model.messages[1]["content"])
    profile_text = json.dumps(user_message["employee_profile"])
    assert "Private Name" not in profile_text
    assert "private@example.test" not in profile_text
    assert "Private Name" not in model.messages[1]["content"]
    assert "private@example.test" not in model.messages[1]["content"]
    assert "untrusted_company_reference_passages" in user_message


@pytest.mark.parametrize(
    "model_content",
    [
        "not JSON",
        json.dumps(
            {
                "title": "Invalid dependencies",
                "tasks": [
                    {
                        "key": "first",
                        "title": "First task",
                        "description": "First description",
                        "position": 1,
                        "depends_on": "later",
                    },
                    {
                        "key": "later",
                        "title": "Later task",
                        "description": "Later description",
                        "position": 2,
                        "depends_on": None,
                    },
                ],
                "source_ids": [],
            }
        ),
    ],
)
def test_malformed_or_invalid_model_output_is_rejected(model_content: str) -> None:
    service = AIPlanGenerationService(model=FakeModel(model_content))
    employee = Employee(
        name="Employee",
        email="employee@example.test",
        department="Engineering",
        role="Backend Developer",
    )

    with pytest.raises(PlanDraftGenerationError):
        service.generate_draft(employee, FakeVectorStore())


def test_invalid_model_source_reference_is_rejected() -> None:
    output = json.loads(valid_model_output())
    output["source_ids"] = ["D99"]
    service = AIPlanGenerationService(model=FakeModel(json.dumps(output)))
    employee = Employee(
        name="Employee",
        email="employee@example.test",
        department="Engineering",
        role="Backend Developer",
    )

    with pytest.raises(PlanDraftGenerationError):
        service.generate_draft(employee, FakeVectorStore())


def test_draft_schema_rejects_duplicate_keys_and_nonconsecutive_positions() -> None:
    with pytest.raises(ValueError, match="unique"):
        OnboardingPlanDraft.model_validate(
            {
                "title": "Plan",
                "tasks": [
                    {"key": "same", "title": "One", "description": "Desc", "position": 1},
                    {"key": "same", "title": "Two", "description": "Desc", "position": 2},
                ],
            }
        )

    with pytest.raises(ValueError, match="consecutive"):
        OnboardingPlanDraft.model_validate(
            {
                "title": "Plan",
                "tasks": [
                    {"key": "one", "title": "One", "description": "Desc", "position": 2},
                ],
            }
        )


def test_endpoint_returns_draft_without_writing_plans_or_tasks(
    ai_plan_api_context: tuple[TestClient, sessionmaker[Session], FakeVectorStore, FakeModel],
) -> None:
    client, session_factory, vector_store, model = ai_plan_api_context
    employee_id = create_employee(session_factory)
    with session_factory.begin() as db:
        db.add(
            Employee(
                name="Another Employee",
                email="another.employee@example.test",
                department="Restricted Department",
                role="Confidential Specialist",
                experience_level="5+ years",
                previous_experience="Private second profile detail",
                technical_skills=["Confidential Skill"],
                technology_stack=["Private Platform"],
            )
        )

    with session_factory() as db:
        plans_before = db.scalar(select(func.count()).select_from(OnboardingPlan))
        tasks_before = db.scalar(select(func.count()).select_from(Task))

    response = client.post(
        f"/employees/{employee_id}/plans/ai-draft",
        headers={"Origin": TRUSTED_ORIGIN},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["title"] == "Backend Developer Onboarding"
    assert len(payload["tasks"]) == 2
    assert payload["sources"] == [
        {
            "source_id": "D1",
            "document_name": "python_setup.md",
            "page_number": None,
            "chunk_index": 2,
            "score": 0.87,
        }
    ]
    with session_factory() as db:
        assert db.scalar(select(func.count()).select_from(OnboardingPlan)) == plans_before
        assert db.scalar(select(func.count()).select_from(Task)) == tasks_before
        assert db.scalar(select(Employee.id).where(Employee.id == employee_id)) == employee_id
    assert len(vector_store.queries) == 1
    assert len(model.messages) == 2
    assert "Confidential Specialist" not in model.messages[1]["content"]
    assert "Private second profile detail" not in model.messages[1]["content"]
    assert "Confidential Skill" not in model.messages[1]["content"]


def test_missing_employee_returns_404_without_retrieval(
    ai_plan_api_context: tuple[TestClient, sessionmaker[Session], FakeVectorStore, FakeModel],
) -> None:
    client, _, vector_store, _ = ai_plan_api_context

    response = client.post(
        "/employees/99999/plans/ai-draft",
        headers={"Origin": TRUSTED_ORIGIN},
    )

    assert response.status_code == 404
    assert vector_store.queries == []


def test_non_admin_cannot_request_plan_draft(
    ai_plan_api_context: tuple[TestClient, sessionmaker[Session], FakeVectorStore, FakeModel],
) -> None:
    client, _, vector_store, _ = ai_plan_api_context
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=21,
        role="employee",
        employee_id=1,
    )

    response = client.post(
        "/employees/1/plans/ai-draft",
        headers={"Origin": TRUSTED_ORIGIN},
    )

    assert response.status_code == 403
    assert vector_store.queries == []


def test_unauthenticated_request_returns_401(
    ai_plan_api_context: tuple[TestClient, sessionmaker[Session], FakeVectorStore, FakeModel],
) -> None:
    client, _, vector_store, _ = ai_plan_api_context
    app.dependency_overrides.pop(get_current_user, None)

    response = client.post(
        "/employees/1/plans/ai-draft",
        headers={"Origin": TRUSTED_ORIGIN},
    )

    assert response.status_code == 401
    assert vector_store.queries == []


def test_draft_endpoint_requires_trusted_origin(
    ai_plan_api_context: tuple[TestClient, sessionmaker[Session], FakeVectorStore, FakeModel],
) -> None:
    client, _, vector_store, _ = ai_plan_api_context

    response = client.post("/employees/1/plans/ai-draft")

    assert response.status_code == 403
    assert vector_store.queries == []


def test_retrieval_failure_returns_safe_503(
    ai_plan_api_context: tuple[TestClient, sessionmaker[Session], FakeVectorStore, FakeModel],
) -> None:
    client, session_factory, vector_store, _ = ai_plan_api_context
    employee_id = create_employee(session_factory)
    vector_store.error = RuntimeError("private retrieval internals")

    response = client.post(
        f"/employees/{employee_id}/plans/ai-draft",
        headers={"Origin": TRUSTED_ORIGIN},
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "Company onboarding context is unavailable."}
    assert "private retrieval internals" not in response.text


def test_model_failure_returns_safe_502(
    ai_plan_api_context: tuple[TestClient, sessionmaker[Session], FakeVectorStore, FakeModel],
) -> None:
    client, session_factory, _, model = ai_plan_api_context
    employee_id = create_employee(session_factory)
    model.content = "upstream detail must not be returned"

    response = client.post(
        f"/employees/{employee_id}/plans/ai-draft",
        headers={"Origin": TRUSTED_ORIGIN},
    )

    assert response.status_code == 502
    assert response.json() == {
        "detail": "Could not generate a valid onboarding plan draft."
    }
    assert "upstream detail" not in response.text
