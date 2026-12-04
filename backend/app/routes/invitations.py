import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.dependencies.auth import require_admin, require_trusted_origin
from backend.app.database import get_db
from backend.app.models import User
from backend.app.schemas.invitation import (
    InvitationActivationResponse,
    InvitationActivateRequest,
    InvitationCreateRequest,
    InvitationCreateResponse,
    InvitationInspectRequest,
    InvitationResponse,
    InvitationValidityResponse,
)
from backend.app.services.invitation_service import (
    InvitationConflictError,
    InvitationEmployeeNotFoundError,
    InvitationNotFoundError,
    InvalidInvitationError,
    activate_invitation,
    create_invitation,
    inspect_invitation,
    list_pending_invitations,
    revoke_invitation,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/invitations", tags=["invitations"])


@router.post(
    "",
    response_model=InvitationCreateResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_trusted_origin)],
)
def create_invitation_route(
    request: InvitationCreateRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> InvitationCreateResponse:
    try:
        invitation, token = create_invitation(
            db,
            email=request.email,
            role=request.role,
            created_by_user_id=admin.id,
            employee_id=request.employee_id,
        )
    except InvitationEmployeeNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found.",
        ) from exc
    except InvitationConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    invitation_response = InvitationResponse.model_validate(invitation)
    return InvitationCreateResponse(
        **invitation_response.model_dump(),
        token=token,
    )


@router.get("", response_model=list[InvitationResponse])
def get_pending_invitations(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[InvitationResponse]:
    del admin
    return list_pending_invitations(db)


@router.post(
    "/{invitation_id}/revoke",
    response_model=InvitationResponse,
    dependencies=[Depends(require_trusted_origin)],
)
def revoke_invitation_route(
    invitation_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> InvitationResponse:
    del admin
    try:
        return revoke_invitation(db, invitation_id)
    except InvitationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invitation not found.",
        ) from exc
    except InvitationConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post("/inspect", response_model=InvitationValidityResponse)
def inspect_invitation_route(
    request: InvitationInspectRequest,
    db: Session = Depends(get_db),
) -> InvitationValidityResponse:
    return InvitationValidityResponse(valid=inspect_invitation(db, request.token))


@router.post(
    "/activate",
    response_model=InvitationActivationResponse,
    dependencies=[Depends(require_trusted_origin)],
)
def activate_invitation_route(
    request: InvitationActivateRequest,
    db: Session = Depends(get_db),
) -> InvitationActivationResponse:
    try:
        activate_invitation(db, request.token, request.password)
    except InvalidInvitationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This invitation is invalid or no longer available.",
        ) from exc
    except Exception as exc:
        # SQLAlchemy exception strings can include bound values; never log an
        # activation traceback that could contain a password hash or token hash.
        logger.error("Invitation account activation failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Account activation failed.",
        ) from exc

    return InvitationActivationResponse(
        message="Account activated. You can now sign in."
    )
