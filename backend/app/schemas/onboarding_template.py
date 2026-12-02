from pydantic import BaseModel, ConfigDict, Field, model_validator


class OnboardingTemplateSeedTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    position: int = Field(ge=1)
    depends_on: str | None = None


class OnboardingTemplateSeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    department: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1)
    tasks: list[OnboardingTemplateSeedTask] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_tasks(self) -> "OnboardingTemplateSeed":
        keys: set[str] = set()
        for expected_position, task in enumerate(self.tasks, start=1):
            if task.position != expected_position:
                raise ValueError("Task positions must be consecutive starting at 1.")
            if not task.key.strip() or task.key in keys:
                raise ValueError("Task keys must be non-empty and unique per template.")
            if task.depends_on is not None:
                if task.depends_on == task.key:
                    raise ValueError("A task cannot depend on itself.")
                if task.depends_on not in keys:
                    raise ValueError("A task dependency must reference an earlier task.")
            keys.add(task.key)
        return self


class OnboardingTemplateSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    department: str
    role: str
    description: str
    is_active: bool


class OnboardingTemplateTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    position: int
    depends_on_task_id: int | None


class OnboardingTemplateDetail(OnboardingTemplateSummary):
    tasks: list[OnboardingTemplateTaskResponse]
