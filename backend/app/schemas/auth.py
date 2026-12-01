from typing import Literal

from pydantic import BaseModel, ConfigDict


class CurrentUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    role: Literal["employee", "manager", "admin"]
    employee_id: int | None


class LoginRequest(BaseModel):
    email: str
    password: str


class AuthActionResponse(BaseModel):
    message: str
