import logging
import time

from app.clients.llm.llm_client_interface import LlmClientInterface
from app.domain.errors import LlmError
from app.observability.metrics.metrics_interface import MetricsInterface
from app.services.models import Answer, AskQuery

logger: logging.Logger = logging.getLogger(__name__)


class AgentService:
    """Answers a question with the help of a language model. Knows nothing about HTTP."""

    def __init__(self, llm_client: LlmClientInterface, metrics: MetricsInterface) -> None:
        """Take the model client and the metrics from outside (dependency injection)."""
        self._llm_client = llm_client
        self._metrics = metrics

    def ask(self, query: AskQuery) -> Answer:
        """Send the question to the model and return its answer; the errors of the model go up unchanged."""
        started_at = time.monotonic()

        try:
            answer_text = self._llm_client.ask_llm(query.question)
        except LlmError:
            self._metrics.increment("agent.errors")
            raise

        duration_ms = (time.monotonic() - started_at) * 1000

        self._metrics.increment("agent.questions")
        self._metrics.timing("agent.duration", duration_ms)
        logger.info("Question answered in %.1f ms", duration_ms)

        return Answer(text=answer_text)
