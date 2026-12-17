from typing import Annotated

from fastapi import APIRouter, Depends

from app.handlers.mappers import answer_to_out
from app.handlers.schemas import AnswerOut, AskRequest
from app.services.agent_service import AgentService
from app.services.models import AskQuery

router = APIRouter(prefix="/api/agent")


def get_agent_service() -> AgentService:
    """Dependency Provider of the service; main.py replaces it with the real one."""
    raise NotImplementedError


AgentServiceDependency = Annotated[AgentService, Depends(get_agent_service)]


@router.post("/ask", response_model=AnswerOut, status_code=200)
def ask_agent(body: AskRequest, service: AgentServiceDependency):
    """Send a question to the assistant and return its answer."""

    answer = service.ask(AskQuery(question=body.question))
    return answer_to_out(answer)
