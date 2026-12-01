import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy.orm import Session

from backend.app import database
from backend.app.agents.graph import create_employee_agent_graph
from backend.app.dependencies.auth import get_current_user, require_trusted_origin
from backend.app.models import Employee, User
from backend.app.routes.knowledge import (
    get_answer_generation_service,
    get_vector_store,
)
from backend.app.schemas.agent import AgentChatRequest, AgentChatResponse
from backend.app.services.answer_generation import AnswerGenerationService
from backend.app.services.vector_store import VectorStore

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/agent", tags=["agent"])


def _extract_final_response(graph_result: Any) -> str:
    if not isinstance(graph_result, dict):
        raise ValueError("Agent returned an invalid response structure.")

    messages = graph_result.get("messages")
    if not isinstance(messages, list):
        raise ValueError("Agent response did not contain messages.")

    for message in reversed(messages):
        if not isinstance(message, AIMessage) or message.tool_calls:
            continue

        content = message.content
        if isinstance(content, str) and content.strip():
            return content.strip()
        if isinstance(content, list):
            text_parts = [
                block["text"]
                for block in content
                if isinstance(block, dict)
                and isinstance(block.get("text"), str)
            ]
            response = "".join(text_parts).strip()
            if response:
                return response

    raise ValueError("Agent did not return a final assistant response.")


@router.post(
    "/chat",
    response_model=AgentChatResponse,
    dependencies=[Depends(require_trusted_origin)],
)
def agent_chat(
    request: AgentChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(database.get_db),
    vector_store: VectorStore = Depends(get_vector_store),
    answer_service: AnswerGenerationService = Depends(
        get_answer_generation_service
    ),
) -> AgentChatResponse:
    if current_user.role != "employee":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee access required.",
        )

    if current_user.employee_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An active employee account is required.",
        )

    employee = db.get(Employee, current_user.employee_id)
    if employee is None or not employee.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An active employee account is required.",
        )

    try:
        graph = create_employee_agent_graph(
            employee_id=employee.id,
            session_factory=database.SessionLocal,
            vector_store=vector_store,
            answer_generation_service=answer_service,
        )
        result = graph.invoke(
            {"messages": [HumanMessage(content=request.message)]}
        )
        response = _extract_final_response(result)
    except Exception as exc:
        logger.exception("Employee agent request failed.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The onboarding assistant could not complete the request.",
        ) from exc

    return AgentChatResponse(response=response)
