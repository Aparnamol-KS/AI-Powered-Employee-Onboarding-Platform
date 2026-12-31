import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from langchain_core.messages import AIMessage, HumanMessage

from backend.app import database
from backend.app.agents.graph import create_employee_agent_graph, knowledge_tool_result
from backend.app.dependencies.auth import require_employee, require_trusted_origin
from backend.app.dependencies.coworker_budget import require_coworker_budget
from backend.app.models import Employee
from backend.app.routes.knowledge import (
    get_answer_generation_service,
    get_vector_store,
)
from backend.app.schemas.agent import AgentChatRequest, AgentChatResponse
from backend.app.schemas.knowledge import KnowledgeAnswerResponse
from backend.app.services.answer_generation import AnswerGenerationService
from backend.app.services.knowledge_index import KnowledgeIndexUnavailable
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
    response_model_exclude_unset=True,
    dependencies=[Depends(require_trusted_origin)],
)
def agent_chat(
    request: AgentChatRequest,
    employee: Employee = Depends(require_employee),
    _budget: None = Depends(require_coworker_budget),
    vector_store: VectorStore = Depends(get_vector_store),
    answer_service: AnswerGenerationService = Depends(
        get_answer_generation_service
    ),
) -> AgentChatResponse:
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
        knowledge_result = knowledge_tool_result(result.get("messages", []))
        if knowledge_result is not None:
            answer = KnowledgeAnswerResponse.model_validate_json(knowledge_result.content)
            return AgentChatResponse(
                response=answer.answer, status=answer.status, sources=answer.sources
            )
        response = _extract_final_response(result)
    except KnowledgeIndexUnavailable as exc:
        raise HTTPException(status_code=503, detail="The knowledge index is unavailable.") from exc
    except Exception as exc:
        logger.exception("Employee agent request failed.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The onboarding assistant could not complete the request.",
        ) from exc

    return AgentChatResponse(response=response)
