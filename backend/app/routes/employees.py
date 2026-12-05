import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.app.database import get_db
from backend.app.dependencies.auth import (
    get_current_user,
    require_admin,
    require_trusted_origin,
)
from backend.app.models import Employee, Invitation, ManagerAssignment, OnboardingTemplate, User
from backend.app.schemas.employee import (
    EmployeeAccountStatus,
    EmployeeCreate,
    EmployeeResponse,
    EmployeeUpdate,
)
from backend.app.services.onboarding_template_service import (
    get_active_template,
    template_matches_employee,
)
from backend.app.services.employee_service import delete_employee as delete_employee_record

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/employees", tags=["employees"])


@router.post(
    "",
    response_model=EmployeeResponse,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
)
def create_employee(
    employee_data: EmployeeCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> Employee:
    del admin
    employee_data_values = employee_data.model_dump()
    template_id = employee_data_values.pop("template_id")
    template = None
    if template_id is not None:
        template = get_active_template(db, template_id)
        if template is None or not template_matches_employee(
            template,
            department=employee_data.department,
            role=employee_data.role,
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Select an active template that matches the employee's department and role.",
            )

    employee = Employee(**employee_data_values, onboarding_template=template)
    db.add(employee)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An employee with this email already exists.",
        ) from exc

    db.refresh(employee)
    return employee


@router.get(
    "",
    response_model=list[EmployeeResponse],
    response_model_exclude_none=True,
)
def list_employees(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Employee]:
    statement = select(Employee).options(selectinload(Employee.onboarding_template))

    if current_user.role == "employee":
        if current_user.employee_id is None:
            return []
        statement = statement.where(Employee.id == current_user.employee_id)
    elif current_user.role == "manager":
        statement = (
            statement.join(
                ManagerAssignment,
                ManagerAssignment.employee_id == Employee.id,
            )
            .where(ManagerAssignment.manager_user_id == current_user.id)
        )
    elif current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to view employees.",
        )

    statement = statement.order_by(Employee.id)
    employees = list(db.scalars(statement).all())
    if current_user.role != "admin":
        return employees

    account_statuses = _get_employee_account_statuses(db, employees)
    invitation_eligible_ids = _get_invitation_eligible_employee_ids(db, employees)
    return [
        EmployeeResponse.model_validate(employee).model_copy(
            update={
                "account_status": account_statuses[employee.id],
                "invitation_eligible": employee.id in invitation_eligible_ids,
            }
        )
        for employee in employees
    ]


def _get_employee_account_statuses(
    db: Session,
    employees: list[Employee],
) -> dict[int, EmployeeAccountStatus]:
    employee_ids = [employee.id for employee in employees]
    if not employee_ids:
        return {}

    linked_employee_ids = set(
        db.scalars(
            select(User.employee_id).where(
                User.employee_id.in_(employee_ids),
                User.employee_id.is_not(None),
            )
        ).all()
    )
    existing_account_for_email = (
        select(User.id).where(User.email == Invitation.email).exists()
    )
    linked_account_for_employee = (
        select(User.id).where(User.employee_id == Invitation.employee_id).exists()
    )
    pending_employee_ids = set(
        db.scalars(
            select(Invitation.employee_id)
            .join(Employee, Employee.id == Invitation.employee_id)
            .where(
                Invitation.employee_id.in_(employee_ids),
                Invitation.role.in_(("employee", "manager")),
                Invitation.used_at.is_(None),
                Invitation.revoked_at.is_(None),
                Invitation.expires_at > datetime.now(timezone.utc),
                Employee.is_active.is_(True),
                func.lower(func.trim(Employee.email)) == Invitation.email,
                ~existing_account_for_email,
                ~linked_account_for_employee,
            )
            .distinct()
        ).all()
    )

    return {
        employee_id: (
            "activated"
            if employee_id in linked_employee_ids
            else "invitation_pending"
            if employee_id in pending_employee_ids
            else "no_account"
        )
        for employee_id in employee_ids
    }


def _get_invitation_eligible_employee_ids(
    db: Session,
    employees: list[Employee],
) -> set[int]:
    employee_ids = [employee.id for employee in employees]
    if not employee_ids:
        return set()

    normalized_email = func.lower(func.trim(Employee.email))
    has_linked_user = select(User.id).where(User.employee_id == Employee.id).exists()
    has_user_for_email = (
        select(User.id).where(User.email == normalized_email).exists()
    )
    has_active_invitation = (
        select(Invitation.id)
        .where(
            Invitation.email == normalized_email,
            Invitation.used_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.expires_at > datetime.now(timezone.utc),
        )
        .exists()
    )
    return set(
        db.scalars(
            select(Employee.id).where(
                Employee.id.in_(employee_ids),
                Employee.is_active.is_(True),
                ~has_linked_user,
                ~has_user_for_email,
                ~has_active_invitation,
            )
        ).all()
    )


@router.patch(
    "/{employee_id}",
    response_model=EmployeeResponse,
    response_model_exclude_none=True,
    dependencies=[Depends(require_trusted_origin)],
)
def update_employee(
    employee_id: int,
    employee_data: EmployeeUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> Employee:
    del admin
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found.",
        )

    changes = employee_data.model_dump(exclude_unset=True)
    if (
        "experience_level" in changes
        and changes["experience_level"] is None
        and employee.experience_level is not None
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Experience level cannot be cleared once set.",
        )

    selected_template: OnboardingTemplate | None = None
    department = changes.get("department", employee.department)
    role = changes.get("role", employee.role)
    if "template_id" in changes:
        template_id = changes["template_id"]
        if template_id is not None:
            selected_template = get_active_template(db, template_id)
            if selected_template is None or not template_matches_employee(
                selected_template,
                department=department,
                role=role,
            ):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Select an active template that matches the employee's department and role.",
                )
    elif "department" in changes or "role" in changes:
        if employee.template_id is not None:
            selected_template = db.get(OnboardingTemplate, employee.template_id)
            if (
                selected_template is None
                or not selected_template.is_active
                or not template_matches_employee(
                    selected_template,
                    department=department,
                    role=role,
                )
            ):
                changes["template_id"] = None

    new_email = changes.get("email")
    old_email = employee.email.strip().lower()
    if new_email is not None and new_email != old_email:
        linked_user_id = db.scalar(
            select(User.id).where(User.employee_id == employee_id).limit(1)
        )
        if linked_user_id is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email cannot be changed while an account is linked to this employee.",
            )

        pending_invitation_id = db.scalar(
            select(Invitation.id)
            .where(
                Invitation.used_at.is_(None),
                Invitation.revoked_at.is_(None),
                Invitation.expires_at > datetime.now(timezone.utc),
                (
                    (Invitation.employee_id == employee_id)
                    | (Invitation.email == old_email)
                ),
            )
            .limit(1)
        )
        if pending_invitation_id is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email cannot be changed while a pending invitation exists.",
            )

    for field_name, value in changes.items():
        setattr(employee, field_name, value)
    if "template_id" in changes:
        employee.onboarding_template = selected_template if changes["template_id"] is not None else None

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An employee with this email already exists.",
        ) from exc

    db.refresh(employee)
    return employee


@router.delete(
    "/{employee_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_trusted_origin)],
)
def delete_employee_route(
    employee_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> Response:
    del admin
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found.",
        )

    try:
        delete_employee_record(db, employee)
        db.commit()
    except Exception as exc:
        db.rollback()
        # Avoid logging SQL parameters or employee data from database errors.
        logger.error("Employee deletion failed (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete the employee and associated data.",
        ) from exc

    return Response(status_code=status.HTTP_204_NO_CONTENT)
