from datetime import datetime
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EmployeeAccountStatus = Literal[
    "activated",
    "invitation_pending",
    "no_account",
]


class EmployeeCreate(BaseModel):
    name: str = Field(min_length=1)
    email: str = Field(min_length=1)
    department: str = Field(min_length=1)
    role: str = Field(min_length=1)


class EmployeeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    department: str
    role: str
    is_active: bool
    created_at: datetime
    account_status: EmployeeAccountStatus | None = None
    invitation_eligible: bool | None = None


class EmployeeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1)
    email: str | None = Field(default=None, min_length=1, max_length=320)
    department: str | None = Field(default=None, min_length=1)
    role: str | None = Field(default=None, min_length=1)

    @field_validator("name", "department", "role")
    @classmethod
    def trim_required_text(cls, value: str | None) -> str:
        if value is None or not value.strip():
            raise ValueError("This field must not be empty.")
        return value.strip()

    @field_validator("email")
    @classmethod
    def normalize_and_validate_email(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("Email must not be empty.")
        email = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Enter a valid email address.")
        return email

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "EmployeeUpdate":
        if not self.model_fields_set:
            raise ValueError("Provide at least one employee field to update.")
        return self
