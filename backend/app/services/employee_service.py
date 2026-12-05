"""Database operations for employee records."""

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from backend.app.models import (
    Employee,
    Invitation,
    ManagerAssignment,
    OnboardingPlan,
    Task,
    User,
    UserSession,
)


def delete_employee(db: Session, employee: Employee) -> None:
    """Delete an employee and exclusively owned data in the caller's transaction.

    Shared templates and company documents are intentionally not touched. Admin
    accounts are retained and detached from the employee; employee and manager
    accounts linked to this employee are removed with their sessions.
    """
    employee_id = employee.id
    plan_ids = select(OnboardingPlan.id).where(
        OnboardingPlan.employee_id == employee_id
    )

    linked_user = db.scalar(
        select(User)
        .where(User.employee_id == employee_id)
        .with_for_update()
    )

    # Tasks reference plans, and task prerequisites can reference other tasks
    # within a plan, so remove the complete task set before removing its plans.
    db.execute(delete(Task).where(Task.plan_id.in_(plan_ids)))
    db.execute(delete(OnboardingPlan).where(OnboardingPlan.employee_id == employee_id))

    # Remove invitations explicitly linked to this employee. Invitations created
    # by a linked non-admin user but belonging to others are retained below.
    db.execute(delete(Invitation).where(Invitation.employee_id == employee_id))
    db.execute(
        delete(ManagerAssignment).where(ManagerAssignment.employee_id == employee_id)
    )

    if linked_user is not None:
        if linked_user.role == "admin":
            # Administrative accounts are not employee-owned data and must live
            # on even when their optional employee association is removed.
            linked_user.employee_id = None
        else:
            db.execute(
                delete(ManagerAssignment).where(
                    ManagerAssignment.manager_user_id == linked_user.id
                )
            )
            db.execute(
                update(Invitation)
                .where(Invitation.created_by_user_id == linked_user.id)
                .values(created_by_user_id=None)
            )
            db.execute(
                delete(UserSession).where(UserSession.user_id == linked_user.id)
            )
            db.delete(linked_user)

    db.delete(employee)
