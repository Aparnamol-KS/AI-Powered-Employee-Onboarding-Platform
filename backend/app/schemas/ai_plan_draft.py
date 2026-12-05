import re
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class AIGeneratedPlanTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=2000)
    position: int = Field(strict=True, ge=1, le=30)
    depends_on: str | None = Field(default=None, max_length=80)

    @field_validator("key", "depends_on")
    @classmethod
    def normalize_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", normalized):
            raise ValueError("Task keys must use letters, numbers, underscores, or hyphens.")
        return normalized

    @field_validator("title", "description")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field must not be empty or whitespace-only.")
        return normalized


class OnboardingPlanDraft(BaseModel):
    """Validated plan content returned for admin preview; it is not persisted."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    tasks: list[AIGeneratedPlanTask] = Field(min_length=1, max_length=30)

    @field_validator("title")
    @classmethod
    def trim_title(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Plan title must not be empty or whitespace-only.")
        return normalized

    @model_validator(mode="after")
    def validate_task_order_and_dependencies(self) -> "OnboardingPlanDraft":
        seen_keys: set[str] = set()
        for expected_position, task in enumerate(self.tasks, start=1):
            if task.position != expected_position:
                raise ValueError("Task positions must be consecutive starting at 1.")
            if task.key in seen_keys:
                raise ValueError("Task keys must be unique.")
            if task.depends_on is not None:
                if task.depends_on == task.key:
                    raise ValueError("A task cannot depend on itself.")
                if task.depends_on not in seen_keys:
                    raise ValueError("Dependencies must reference an earlier task.")
            seen_keys.add(task.key)
        return self


class OnboardingPlanDraftSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(min_length=1, max_length=20)
    document_name: str = Field(min_length=1, max_length=255)
    page_number: int | None = Field(default=None, ge=1)
    chunk_index: int = Field(ge=0)
    score: float


class OnboardingPlanDraftResponse(OnboardingPlanDraft):
    sources: list[OnboardingPlanDraftSource]


class ApproveAIPlanDraftRequest(OnboardingPlanDraft):
    approval_id: UUID
