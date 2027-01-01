from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool
from sqlalchemy.orm import sessionmaker

from backend.app.agents.graph import (
    EMPLOYEE_AGENT_SYSTEM_PROMPT,
    MAX_TOOL_ROUNDS,
    SCOPE_RESPONSE,
    TASK_COMPLETION_RESPONSE,
    TOOL_LIMIT_RESPONSE,
    _create_groq_model,
    create_employee_agent_graph,
)
from backend.app.schemas.knowledge import KnowledgeSourceResponse
from backend.app.services.answer_generation import AnswerGenerationService
from backend.app.services.vector_store import VectorStore


class FakeModel:
    def __init__(self) -> None:
        self.tools = {}
        self.invocations = 0

    def bind_tools(self, tools):
        self.tools = {agent_tool.name: agent_tool for agent_tool in tools}
        return self

    def invoke(self, messages):
        self.invocations += 1
        if self.invocations == 1:
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "search_knowledge",
                        "args": {"question": "Where is the handbook?"},
                        "id": "knowledge-call-1",
                        "type": "tool_call",
                    }
                ],
            )

        raise AssertionError("Document output must not reach the tool-enabled model")


class FakeVectorStore:
    def search(self, question: str, top_k: int = 5, *, allowed_source_paths: set[str]) -> list:
        assert question == "Where is the handbook?"
        assert top_k == 3
        return []


class FakeAnswerGenerationService:
    def generate_answer(self, question: str, search_results: list):
        return SimpleNamespace(
            answer="The handbook is available in the employee portal.",
            status="answered",
            sources=[],
        )


def build_test_graph(model: FakeModel):
    return create_employee_agent_graph(
        employee_id=41,
        session_factory=sessionmaker(),
        vector_store=cast(VectorStore, FakeVectorStore()),
        answer_generation_service=cast(
            AnswerGenerationService,
            FakeAnswerGenerationService(),
        ),
        model=model,
    )


def test_graph_constructs_with_injected_model() -> None:
    model = FakeModel()

    graph = build_test_graph(model)

    assert graph is not None
    assert set(model.tools) == {
        "get_my_tasks",
        "get_next_task",
        "search_knowledge",
    }


def test_graph_stops_after_knowledge_tool(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "backend.app.agents.tools.search_company_knowledge",
        lambda _db, _role, store, question: store.search(
            question, top_k=3, allowed_source_paths=set()
        ),
    )
    model = FakeModel()
    graph = build_test_graph(model)

    result = graph.invoke(
        {"messages": [HumanMessage(content="Where is the handbook?")]}
    )

    result_message = result["messages"][-1]
    assert isinstance(result_message, ToolMessage)
    assert "The handbook is available in the employee portal." in result_message.content
    assert model.invocations == 1


@pytest.mark.parametrize(("question", "model_reply", "expected"), [
    ("python code to print 10 number", "Use a for loop and print each number.", SCOPE_RESPONSE),
    ("what is the capital of delhi", "Here is a geography answer.", SCOPE_RESPONSE),
    ("Mark my Python setup complete.", TASK_COMPLETION_RESPONSE, TASK_COMPLETION_RESPONSE),
])
def test_first_turn_free_text_is_replaced_with_an_application_reply(question, model_reply, expected):
    class DirectReplyModel(FakeModel):
        def invoke(self, messages):
            self.invocations += 1
            return AIMessage(content=model_reply)

    model = DirectReplyModel()
    result = build_test_graph(model).invoke({"messages": [HumanMessage(content=question)]})

    assert result["messages"][-1].content == expected
    assert len(result["messages"]) == 2
    assert model.invocations == 1


def test_company_python_setup_uses_grounded_knowledge(monkeypatch):
    question = "How should I set up Python for our backend onboarding?"

    class SetupRequestModel(FakeModel):
        def invoke(self, messages):
            self.invocations += 1
            assert self.invocations == 1
            assert question == messages[-1].content
            return AIMessage(content="", tool_calls=[{
                "name": "search_knowledge",
                "args": {"question": question},
                "id": "python-setup",
            }])

    source = KnowledgeSourceResponse(document_name="python_setup.md", page_number=None, chunk_index=0)
    seen_questions = []

    def search(_db, _role, _store, query):
        seen_questions.append(query)
        return []

    def answer(query, _results):
        assert query == question
        return SimpleNamespace(answer="Use the pinned Python version.", status="answered", sources=[source])

    monkeypatch.setattr("backend.app.agents.tools.search_company_knowledge", search)
    monkeypatch.setattr(FakeAnswerGenerationService, "generate_answer", lambda self, *args: answer(*args))
    model = SetupRequestModel()
    result = build_test_graph(model).invoke({"messages": [HumanMessage(content=question)]})

    assert seen_questions == [question]
    assert isinstance(result["messages"][-1], ToolMessage)
    assert "python_setup.md" in result["messages"][-1].content
    assert model.invocations == 1


def test_system_prompt_hides_internal_ids_and_requires_real_prerequisite_facts() -> None:
    assert "never show task IDs, plan IDs, or database positions" in EMPLOYEE_AGENT_SYSTEM_PROMPT
    assert "never infer one from nearby tasks, IDs, or ordering" in EMPLOYEE_AGENT_SYSTEM_PROMPT
    assert "prerequisite title, description, and current status" in EMPLOYEE_AGENT_SYSTEM_PROMPT
    assert "Never mention tool names" in EMPLOYEE_AGENT_SYSTEM_PROMPT


def test_system_prompt_fetches_current_task_information_for_progress_questions() -> None:
    assert "call get_my_tasks and base statements on its current result" in EMPLOYEE_AGENT_SYSTEM_PROMPT
    assert "completed or pending tasks, or progress" in EMPLOYEE_AGENT_SYSTEM_PROMPT


def test_system_prompt_uses_next_task_for_next_step_requests() -> None:
    assert "call get_next_task for the current recommendation" in EMPLOYEE_AGENT_SYSTEM_PROMPT
    assert "For questions about why a particular task cannot start" in EMPLOYEE_AGENT_SYSTEM_PROMPT
    assert "call get_my_tasks and use that task's explicit prerequisite details" in EMPLOYEE_AGENT_SYSTEM_PROMPT


def test_system_prompt_requests_task_specific_document_guidance() -> None:
    assert "search_knowledge for instructions related to its title and description" in EMPLOYEE_AGENT_SYSTEM_PROMPT
    assert "so the knowledge answer can address the task" in EMPLOYEE_AGENT_SYSTEM_PROMPT


def test_system_prompt_preserves_multiple_plan_behavior() -> None:
    assert "may have multiple onboarding plans" in EMPLOYEE_AGENT_SYSTEM_PROMPT
    assert "do not assume one plan is active" in EMPLOYEE_AGENT_SYSTEM_PROMPT
    assert "existing across-plan recommendation" in EMPLOYEE_AGENT_SYSTEM_PROMPT


@pytest.mark.parametrize(("calls_per_round", "expected_rounds"), [(1, MAX_TOOL_ROUNDS), (2, 0)])
def test_graph_bounds_tool_rounds_and_batch_size(monkeypatch, calls_per_round, expected_rounds):
    tool_calls = 0

    @tool
    def get_next_task() -> str:
        """Return the next task."""
        nonlocal tool_calls
        tool_calls += 1
        return "Review the handbook."

    monkeypatch.setattr(
        "backend.app.agents.graph.create_employee_tools", lambda *args: [get_next_task]
    )

    class RepeatingModel(FakeModel):
        def invoke(self, messages):
            self.invocations += 1
            return AIMessage(content="", tool_calls=[
                {"name": "get_next_task", "args": {}, "id": f"{self.invocations}-{i}"}
                for i in range(calls_per_round)
            ])

    model = RepeatingModel()
    result = build_test_graph(model).invoke({"messages": [HumanMessage(content="What next?")]})

    assert result["messages"][-1].content == TOOL_LIMIT_RESPONSE
    assert tool_calls == expected_rounds
    assert model.invocations == expected_rounds + 1


def test_router_passes_groq_limits(monkeypatch):
    monkeypatch.setattr("langchain_groq.ChatGroq", lambda **settings: settings)
    settings = _create_groq_model("test-model")
    assert settings["timeout"] == 8
    assert settings["max_retries"] == 0
    assert settings["max_tokens"] == 1024
