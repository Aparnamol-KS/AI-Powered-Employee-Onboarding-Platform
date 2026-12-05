"""Persist an admin-approved AI plan draft atomically and idempotently."""

from __future__ import annotations

import hashlib
import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.app.models import OnboardingPlan, Task
from backend.app.schemas.ai_plan_draft import OnboardingPlanDraft


class PlanApprovalConflictError(RuntimeError):
    """Raised when an approval ID is reused with a different employee or plan."""


class PlanApprovalPersistenceError(RuntimeError):
    """Raised when an approved plan could not be persisted atomically."""


def fingerprint_plan_content(employee_id: int, draft: OnboardingPlanDraft) -> str:
    normalized_content = {
        "employee_id": employee_id,
        "title": draft.title,
        "tasks": [
            {
                "key": task.key,
                "title": task.title,
                "description": task.description,
                "position": task.position,
                "depends_on": task.depends_on,
            }
            for task in draft.tasks
        ],
    }
    canonical_json = json.dumps(
        normalized_content,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def _find_plan_by_approval_id(db: Session, approval_id: UUID) -> OnboardingPlan | None:
    statement = (
        select(OnboardingPlan)
        .options(selectinload(OnboardingPlan.tasks))
        .where(OnboardingPlan.approval_id == approval_id)
    )
    return db.scalar(statement)


def _resolve_existing_plan(
    existing: OnboardingPlan | None,
    *,
    employee_id: int,
    fingerprint: str,
) -> tuple[OnboardingPlan, bool] | None:
    if existing is None:
        return None
    if (
        existing.employee_id != employee_id
        or existing.approval_fingerprint != fingerprint
    ):
        raise PlanApprovalConflictError
    return existing, False


def approve_ai_plan_draft(
    db: Session,
    employee_id: int,
    approval_id: UUID,
    draft: OnboardingPlanDraft,
) -> tuple[OnboardingPlan, bool]:
    """Save one approved draft; return (plan, newly_created)."""
    fingerprint = fingerprint_plan_content(employee_id, draft)
    try:
        existing = _find_plan_by_approval_id(db, approval_id)
    except Exception as exc:
        db.rollback()
        raise PlanApprovalPersistenceError(
            "Could not check the approval identifier."
        ) from exc
    resolved = _resolve_existing_plan(
        existing,
        employee_id=employee_id,
        fingerprint=fingerprint,
    )
    if resolved is not None:
        return resolved

    plan = OnboardingPlan(
        employee_id=employee_id,
        title=draft.title,
        template_id=None,
        approval_id=approval_id,
        approval_fingerprint=fingerprint,
    )
    task_ids_by_key: dict[str, int] = {}

    try:
        db.add(plan)
        db.flush()

        for task_data in draft.tasks:
            task = Task(
                plan_id=plan.id,
                title=task_data.title,
                description=task_data.description,
                position=task_data.position,
                depends_on_task_id=(
                    task_ids_by_key[task_data.depends_on]
                    if task_data.depends_on is not None
                    else None
                ),
            )
            db.add(task)
            db.flush()
            task_ids_by_key[task_data.key] = task.id

        db.commit()
    except IntegrityError as exc:
        db.rollback()
        try:
            # The unique approval constraint serializes concurrent requests.
            # After losing that race, retrieve the winner before resolving the
            # idempotent retry or changed-content conflict.
            existing = _find_plan_by_approval_id(db, approval_id)
            resolved = _resolve_existing_plan(
                existing,
                employee_id=employee_id,
                fingerprint=fingerprint,
            )
        except PlanApprovalConflictError:
            raise
        except Exception as lookup_error:
            raise PlanApprovalPersistenceError(
                "Could not resolve an approval uniqueness conflict."
            ) from lookup_error
        if resolved is not None:
            return resolved
        raise PlanApprovalPersistenceError(
            "Could not persist the approved onboarding plan."
        ) from exc
    except Exception as exc:
        db.rollback()
        raise PlanApprovalPersistenceError(
            "Could not persist the approved onboarding plan."
        ) from exc

    try:
        saved_plan = _find_plan_by_approval_id(db, approval_id)
    except Exception as exc:
        raise PlanApprovalPersistenceError(
            "The approved onboarding plan could not be reloaded."
        ) from exc
    if saved_plan is None:
        raise PlanApprovalPersistenceError(
            "The approved onboarding plan could not be reloaded."
        )
    return saved_plan, True
