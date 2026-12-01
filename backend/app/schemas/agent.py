from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_AGENT_MESSAGE_LENGTH = 4000


class AgentChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(max_length=MAX_AGENT_MESSAGE_LENGTH)

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        message = value.strip()
        if not message:
            raise ValueError("message must not be empty or whitespace-only")
        return message


class AgentChatResponse(BaseModel):
    response: str
