from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class OnboardingPlanCreate(BaseModel):
    title: str = Field(min_length=1)


class OnboardingPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    template_id: int | None = None
    title: str
    created_at: datetime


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


class OnboardingPlanDetailResponse(OnboardingPlanResponse):
    tasks: list[TaskResponse]
