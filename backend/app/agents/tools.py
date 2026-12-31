"""Read-only tools for the employee Coworker."""

from __future__ import annotations

import json
from typing import Annotated

from langchain_core.tools import BaseTool, tool
from pydantic import Field
from sqlalchemy.orm import Session, sessionmaker

from backend.app.models import Employee, Task
from backend.app.schemas.knowledge import MAX_QUESTION_LENGTH
from backend.app.services.answer_generation import AnswerGenerationService
from backend.app.services.knowledge_retrieval import search_company_knowledge
from backend.app.services.task_service import (
    list_employee_tasks,
    recommend_employee_next_task,
)
from backend.app.services.vector_store import VectorStore


MAX_TASK_ROWS = 20
MAX_TASK_RESPONSE_BYTES = 6000
MAX_TASK_LABEL_CHARS = 120
MAX_TASK_DESCRIPTION_CHARS = 240


def _clip(value: str | None, limit: int) -> str | None:
    if value is not None and len(value) > limit:
        return value[: limit - 3] + "..."
    return value


def _prerequisite_details(task: Task) -> dict[str, object]:
    if task.depends_on_task_id is None:
        return {"status": "none", "title": None, "description": None}

    prerequisite = task.prerequisite
    if prerequisite is None or prerequisite.plan_id != task.plan_id:
        return {"status": "unavailable", "title": None, "description": None}

    return {
        "status": prerequisite.status,
        "title": _clip(prerequisite.title, MAX_TASK_LABEL_CHARS),
        "description": _clip(prerequisite.description, MAX_TASK_DESCRIPTION_CHARS),
    }


def _task_details(task: Task) -> dict[str, object]:
    return {
        "task_id": task.id,
        "title": _clip(task.title, MAX_TASK_LABEL_CHARS),
        "description": _clip(task.description, MAX_TASK_DESCRIPTION_CHARS),
        "status": task.status,
        "prerequisite": _prerequisite_details(task),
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
        """Return this employee's role, department, and tasks grouped by plan."""
        with session_factory() as db:
            employee = db.get(Employee, employee_id)
            tasks = list_employee_tasks(db, employee_id, limit=MAX_TASK_ROWS + 1)
            plans_by_id: dict[int, list[dict[str, object]]] = {}
            plans: list[dict[str, object]] = []
            employee_context = (
                {
                    "role": _clip(employee.role, MAX_TASK_LABEL_CHARS),
                    "department": _clip(employee.department, MAX_TASK_LABEL_CHARS),
                }
                if employee is not None
                else None
            )
            result: dict[str, object] = {
                "employee_context": employee_context,
                "plans": plans,
                "truncated": len(tasks) > MAX_TASK_ROWS,
            }

            for task in tasks[:MAX_TASK_ROWS]:
                if task.plan_id not in plans_by_id:
                    plan_tasks: list[dict[str, object]] = []
                    plans_by_id[task.plan_id] = plan_tasks
                    plans.append({
                        "title": _clip(task.plan.title, MAX_TASK_LABEL_CHARS),
                        "created_at": task.plan.created_at.isoformat(),
                        "tasks": plan_tasks,
                    })
                plan_tasks = plans_by_id[task.plan_id]
                plan_tasks.append(_task_details(task))
                if len(json.dumps(result, ensure_ascii=False).encode()) > MAX_TASK_RESPONSE_BYTES:
                    plan_tasks.pop()
                    if not plan_tasks:
                        plans.pop()
                    result["truncated"] = True
                    break
            if not plans:
                result["message"] = "No onboarding tasks are currently assigned."
            return json.dumps(result, ensure_ascii=False)

    @tool
    def get_next_task() -> str:
        """Return the next available task, with its plan and actual prerequisite details."""
        with session_factory() as db:
            task = recommend_employee_next_task(db, employee_id)
            if task is None:
                return json.dumps(
                    {
                        "task": None,
                        "message": "There is no available onboarding task right now.",
                    }
                )
            return json.dumps(
                {
                    "plan_title": _clip(task.plan.title, MAX_TASK_LABEL_CHARS),
                    "plan_created_at": task.plan.created_at.isoformat(),
                    "task": _task_details(task),
                },
                ensure_ascii=False,
            )

    @tool
    def search_knowledge(
        question: Annotated[str, Field(min_length=1, max_length=MAX_QUESTION_LENGTH)],
    ) -> str:
        """Answer a company-document question with grounded sources."""
        with session_factory() as db:
            search_results = search_company_knowledge(db, "employee", vector_store, question)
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

    return [get_my_tasks, get_next_task, search_knowledge]
