import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

InvitableRole = Literal["employee", "manager"]
MAX_INVITATION_TOKEN_LENGTH = 256
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 1024


class InvitationCreateRequest(BaseModel):
    email: str = Field(max_length=320)
    role: InvitableRole = "employee"
    employee_id: int | None = Field(default=None, ge=1)

    @field_validator("email")
    @classmethod
    def validate_and_normalize_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Enter a valid email address.")
        return email


class InvitationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    role: InvitableRole
    employee_id: int | None
    created_at: datetime
    expires_at: datetime
    used_at: datetime | None
    revoked_at: datetime | None


class InvitationCreateResponse(InvitationResponse):
    token: str


class InvitationInspectRequest(BaseModel):
    token: str = Field(min_length=1, max_length=MAX_INVITATION_TOKEN_LENGTH)


class InvitationValidityResponse(BaseModel):
    valid: bool


class InvitationActivateRequest(BaseModel):
    token: str = Field(min_length=1, max_length=MAX_INVITATION_TOKEN_LENGTH)
    password: str = Field(
        min_length=MIN_PASSWORD_LENGTH,
        max_length=MAX_PASSWORD_LENGTH,
    )


class InvitationActivationResponse(BaseModel):
    message: str
