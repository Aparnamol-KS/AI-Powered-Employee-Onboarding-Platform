from __future__ import annotations

from types import SimpleNamespace
from typing import cast

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from sqlalchemy.orm import sessionmaker

from backend.app.agents.graph import (
    EMPLOYEE_AGENT_SYSTEM_PROMPT,
    create_employee_agent_graph,
)
from backend.app.services.answer_generation import AnswerGenerationService
from backend.app.services.vector_store import VectorStore


class FakeModel:
    def __init__(self) -> None:
        self.tools = {}
        self.invocations = 0
        self.second_call_messages = []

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

        self.second_call_messages = messages
        return AIMessage(content="The handbook search returned its answer.")


class FakeVectorStore:
    def search(self, question: str, top_k: int = 5) -> list:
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
        "complete_task",
        "search_knowledge",
    }


def test_graph_runs_tool_and_returns_assistant_response() -> None:
    model = FakeModel()
    graph = build_test_graph(model)

    result = graph.invoke(
        {"messages": [HumanMessage(content="Where is the handbook?")]}
    )

    assert result["messages"][-1].content == "The handbook search returned its answer."
    assert model.invocations == 2


def test_tool_result_is_added_to_conversation_before_assistant_reply() -> None:
    model = FakeModel()
    graph = build_test_graph(model)

    result = graph.invoke(
        {"messages": [HumanMessage(content="Where is the handbook?")]}
    )

    tool_messages = [
        message
        for message in result["messages"]
        if isinstance(message, ToolMessage)
    ]
    assert len(tool_messages) == 1
    assert (
        "The handbook is available in the employee portal."
        in tool_messages[0].content
    )
    assert any(
        isinstance(message, ToolMessage)
        for message in model.second_call_messages
    )
    assert EMPLOYEE_AGENT_SYSTEM_PROMPT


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


def test_system_prompt_combines_task_details_with_document_guidance() -> None:
    assert "search_knowledge for instructions related to its title and description" in EMPLOYEE_AGENT_SYSTEM_PROMPT
    assert "Combine those task facts with only relevant company-document guidance" in EMPLOYEE_AGENT_SYSTEM_PROMPT
    assert "identify document sources from the search result" in EMPLOYEE_AGENT_SYSTEM_PROMPT


def test_system_prompt_preserves_multiple_plan_behavior() -> None:
    assert "may have multiple onboarding plans" in EMPLOYEE_AGENT_SYSTEM_PROMPT
    assert "do not assume one plan is active" in EMPLOYEE_AGENT_SYSTEM_PROMPT
    assert "existing across-plan recommendation" in EMPLOYEE_AGENT_SYSTEM_PROMPT
