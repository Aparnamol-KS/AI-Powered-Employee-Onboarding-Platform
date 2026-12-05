from datetime import date, datetime
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.app.schemas.onboarding_template import OnboardingTemplateSummary

EmployeeAccountStatus = Literal[
    "activated",
    "invitation_pending",
    "no_account",
]
ExperienceLevel = Literal[
    "Fresher",
    "0-1 years",
    "1-3 years",
    "3-5 years",
    "5+ years",
]


def _normalize_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _normalize_string_entries(value: list[str] | None) -> list[str] | None:
    if value is None:
        return None

    entries: list[str] = []
    seen: set[str] = set()
    for entry in value:
        normalized = entry.strip()
        if not normalized:
            raise ValueError("Entries must not be empty or whitespace-only.")
        if len(normalized) > 100:
            raise ValueError("Entries must be 100 characters or fewer.")
        key = normalized.casefold()
        if key not in seen:
            entries.append(normalized)
            seen.add(key)
    return entries or None


class EmployeeCreate(BaseModel):
    name: str = Field(min_length=1)
    email: str = Field(min_length=1)
    department: str = Field(min_length=1)
    role: str = Field(min_length=1)
    experience_level: ExperienceLevel
    previous_experience: str | None = Field(default=None, max_length=4000)
    technical_skills: list[str] | None = Field(default=None, max_length=50)
    technology_stack: list[str] | None = Field(default=None, max_length=50)
    joining_date: date | None = None
    template_id: int | None = Field(default=None, ge=1)

    @field_validator("previous_experience")
    @classmethod
    def normalize_previous_experience(cls, value: str | None) -> str | None:
        return _normalize_optional_text(value)

    @field_validator("technical_skills", "technology_stack")
    @classmethod
    def normalize_entries(cls, value: list[str] | None) -> list[str] | None:
        return _normalize_string_entries(value)


class EmployeeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    department: str
    role: str
    experience_level: ExperienceLevel | None = None
    previous_experience: str | None = None
    technical_skills: list[str] | None = None
    technology_stack: list[str] | None = None
    joining_date: date | None = None
    is_active: bool
    created_at: datetime
    template_id: int | None = None
    onboarding_template: OnboardingTemplateSummary | None = None
    account_status: EmployeeAccountStatus | None = None
    invitation_eligible: bool | None = None


class EmployeeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1)
    email: str | None = Field(default=None, min_length=1, max_length=320)
    department: str | None = Field(default=None, min_length=1)
    role: str | None = Field(default=None, min_length=1)
    experience_level: ExperienceLevel | None = None
    previous_experience: str | None = Field(default=None, max_length=4000)
    technical_skills: list[str] | None = Field(default=None, max_length=50)
    technology_stack: list[str] | None = Field(default=None, max_length=50)
    joining_date: date | None = None
    template_id: int | None = Field(default=None, ge=1)

    @field_validator("previous_experience")
    @classmethod
    def normalize_previous_experience(cls, value: str | None) -> str | None:
        return _normalize_optional_text(value)

    @field_validator("technical_skills", "technology_stack")
    @classmethod
    def normalize_entries(cls, value: list[str] | None) -> list[str] | None:
        return _normalize_string_entries(value)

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
