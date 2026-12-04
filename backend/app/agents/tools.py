"""Employee-scoped tools for the future OnboardIQ agent workflow."""

from __future__ import annotations

import json

from langchain_core.tools import BaseTool, tool
from sqlalchemy.orm import Session, sessionmaker

from backend.app.models import Employee, Task
from backend.app.services.answer_generation import AnswerGenerationService
from backend.app.services.task_service import (
    PrerequisiteNotCompletedError,
    TaskNotFoundError,
    complete_employee_task,
    get_task,
    list_employee_tasks,
    recommend_employee_next_task,
)
from backend.app.services.vector_store import VectorStore


def _prerequisite_details(task: Task) -> dict[str, object]:
    if task.depends_on_task_id is None:
        return {"status": "none", "title": None, "description": None}

    prerequisite = task.prerequisite
    if prerequisite is None or prerequisite.plan_id != task.plan_id:
        return {"status": "unavailable", "title": None, "description": None}

    return {
        "status": prerequisite.status,
        "title": prerequisite.title,
        "description": prerequisite.description,
    }


def _task_details(task: Task) -> dict[str, object]:
    return {
        # The identifier is present only so the model can call complete_task.
        "task_id": task.id,
        "title": task.title,
        "description": task.description,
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
            tasks = list_employee_tasks(db, employee_id)
            plans_by_id: dict[int, dict[str, object]] = {}
            plans: list[dict[str, object]] = []
            for task in tasks:
                if task.plan_id not in plans_by_id:
                    plan = task.plan
                    plan_details: dict[str, object] = {
                        "title": plan.title,
                        "created_at": plan.created_at.isoformat(),
                        "tasks": [],
                    }
                    plans_by_id[task.plan_id] = plan_details
                    plans.append(plan_details)
                plan_tasks = plans_by_id[task.plan_id]["tasks"]
                assert isinstance(plan_tasks, list)
                plan_tasks.append(_task_details(task))
            employee_context = (
                {
                    "role": employee.role,
                    "department": employee.department,
                }
                if employee is not None
                else None
            )
            result: dict[str, object] = {
                "employee_context": employee_context,
                "plans": plans,
            }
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
                    "plan_title": task.plan.title,
                    "plan_created_at": task.plan.created_at.isoformat(),
                    "task": _task_details(task),
                },
                ensure_ascii=False,
            )

    @tool
    def complete_task(task_id: int) -> str:
        """Complete a task using its internal task_id from task results; never show that ID to the employee."""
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
                # The service has already established task ownership before raising
                # this exception, so this lookup can safely supply the blocker facts.
                blocked_task = get_task(db, task_id)
                return json.dumps(
                    {
                        "status": "blocked",
                        "message": "This task cannot be completed until its prerequisite is completed.",
                        "task_title": blocked_task.title,
                        "prerequisite": _prerequisite_details(blocked_task),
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
