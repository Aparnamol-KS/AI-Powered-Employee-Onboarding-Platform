"""Employee-scoped tools for the future OnboardIQ agent workflow."""

from __future__ import annotations

import json

from langchain_core.tools import BaseTool, tool
from sqlalchemy.orm import Session, sessionmaker

from backend.app.models import Task
from backend.app.services.answer_generation import AnswerGenerationService
from backend.app.services.task_service import (
    PrerequisiteNotCompletedError,
    TaskNotFoundError,
    complete_employee_task,
    list_employee_tasks,
    recommend_employee_next_task,
)
from backend.app.services.vector_store import VectorStore


def _task_details(task: Task) -> dict[str, object]:
    return {
        "task_id": task.id,
        "plan_id": task.plan_id,
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "position": task.position,
        "depends_on_task_id": task.depends_on_task_id,
    }


def create_employee_tools(
    employee_id: int,
    session_factory: sessionmaker[Session],
    vector_store: VectorStore,
    answer_generation_service: AnswerGenerationService,
) -> list[BaseTool]:
    """Create tools scoped to one employee, opening a session per task call."""

    @tool
    def get_my_tasks() -> str:
        """Return this employee's onboarding tasks in plan order."""
        with session_factory() as db:
            tasks = list_employee_tasks(db, employee_id)
            return json.dumps({"tasks": [_task_details(task) for task in tasks]})

    @tool
    def get_next_task() -> str:
        """Return this employee's next available onboarding task, if any."""
        with session_factory() as db:
            task = recommend_employee_next_task(db, employee_id)
            if task is None:
                return json.dumps(
                    {
                        "task": None,
                        "message": "There is no available onboarding task right now.",
                    }
                )
            return json.dumps({"task": _task_details(task)})

    @tool
    def complete_task(task_id: int) -> str:
        """Complete one of this employee's tasks after backend validation."""
        with session_factory() as db:
            try:
                task = complete_employee_task(db, employee_id, task_id)
            except TaskNotFoundError:
                return json.dumps(
                    {
                        "status": "not_found",
                        "message": "Task was not found for the current employee.",
                    }
                )
            except PrerequisiteNotCompletedError:
                return json.dumps(
                    {
                        "status": "blocked",
                        "message": "Complete the prerequisite task before this task.",
                    }
                )

            if task.status != "completed":
                return json.dumps(
                    {
                        "status": "not_completed",
                        "message": "The task service did not confirm completion.",
                    }
                )
            return json.dumps(
                {
                    "status": "completed",
                    "message": "Task completed successfully.",
                    "task": _task_details(task),
                }
            )

    @tool
    def search_knowledge(question: str) -> str:
        """Answer a company-document question with grounded sources."""
        search_results = vector_store.search(question, top_k=3)
        answer = answer_generation_service.generate_answer(question, search_results)
        return json.dumps(
            {
                "answer": answer.answer,
                "status": answer.status,
                "sources": [
                    {
                        "document_name": source.document_name,
                        "page_number": source.page_number,
                        "chunk_index": source.chunk_index,
                    }
                    for source in answer.sources
                ],
            },
            ensure_ascii=False,
        )

    return [get_my_tasks, get_next_task, complete_task, search_knowledge]
