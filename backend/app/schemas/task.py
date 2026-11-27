from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TaskCreate(BaseModel):
    title: str = Field(min_length=1)
    description: str | None = None
    position: int


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    title: str
    description: str | None
    position: int
    status: str
    depends_on_task_id: int | None
    completed_at: datetime | None


class NextTaskResponse(BaseModel):
    task: TaskResponse | None
