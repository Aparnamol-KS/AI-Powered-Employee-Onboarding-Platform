from pydantic import BaseModel, ConfigDict, Field, model_validator


class TemplateTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    depends_on: str | None = None


class PlanTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: str = Field(min_length=1)
    department: str | None = None
    plan_title: str = Field(min_length=1)
    tasks: list[TemplateTask] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_task_keys_and_dependencies(self) -> "PlanTemplate":
        previous_keys: set[str] = set()
        for task in self.tasks:
            if not task.key.strip():
                raise ValueError("Task keys must not be blank.")
            if task.key in previous_keys:
                raise ValueError(f"Duplicate task key: {task.key}")
            if task.depends_on is not None:
                if not task.depends_on.strip():
                    raise ValueError("Task dependencies must not be blank.")
                if task.depends_on == task.key:
                    raise ValueError(f"Task {task.key} cannot depend on itself.")
                if task.depends_on not in previous_keys:
                    raise ValueError(
                        f"Task {task.key} must depend on a previous task key."
                    )
            previous_keys.add(task.key)
        return self
