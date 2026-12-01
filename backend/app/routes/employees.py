from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.dependencies.auth import get_current_user, require_admin
from backend.app.models import Employee, ManagerAssignment, User
from backend.app.schemas.employee import EmployeeCreate, EmployeeResponse

router = APIRouter(prefix="/employees", tags=["employees"])


@router.post(
    "",
    response_model=EmployeeResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_employee(
    employee_data: EmployeeCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> Employee:
    del admin
    employee = Employee(**employee_data.model_dump())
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


@router.get("", response_model=list[EmployeeResponse])
def list_employees(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Employee]:
    statement = select(Employee)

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
    return list(db.scalars(statement).all())
