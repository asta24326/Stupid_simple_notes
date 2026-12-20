import logging
import time

from app.clients.llm.embedding_client_interface import EmbeddingClientInterface
from app.clients.llm.llm_client_interface import LlmClientInterface
from app.clients.llm.prompts import SYSTEM_PROMPT, build_user_message
from app.config.constants import (
    AGENT_TIME_BUDGET_SECONDS,
    DOC_CHUNKS_PER_QUESTION,
    MAX_AGENT_STEPS,
    MAX_DOC_DISTANCE,
    MAX_TOOL_CALLS_PER_STEP,
)
from app.domain.chat import ChatMessage, ToolCall
from app.domain.errors import LlmError, SearchError
from app.observability.metrics.metrics_interface import MetricsInterface
from app.repositories.doc_chunks_repository_interface import DocChunksRepositoryInterface
from app.services.agent_tools import AgentTools, ToolOutcome
from app.services.models import Answer, AskQuery

logger: logging.Logger = logging.getLogger(__name__)

LIMIT_REACHED_TEXT = "I could not finish this in the allowed number of steps. Please ask a shorter or simpler question."
TIME_LIMIT_TEXT = "The model answers slowly now, so I could not finish in time. Please try again in a minute."


class AgentService:
    """Answers a question with the help of a language model that may ask for tools. Knows nothing about HTTP.

    The loop: ask the model; if it asks for tools, run them (our code decides what is run) and ask again with the
    results; stop when the model answers with a text, or when a limit is reached (steps, time)."""

    def __init__(
        self,
        llm_client: LlmClientInterface,
        metrics: MetricsInterface,
        embedding_client: EmbeddingClientInterface,
        doc_chunks: DocChunksRepositoryInterface,
        tools: AgentTools,
    ) -> None:
        """Take the model client, the metrics, the search of the documents and the tools (dependency injection)."""
        self._llm_client = llm_client
        self._metrics = metrics
        self._embedding_client = embedding_client
        self._doc_chunks = doc_chunks
        self._tools = tools

    def register_metrics(self) -> None:
        """Register the counters of the assistant with 0 at the start. A counter is created in Graphite by its first
        event, so a panel of a counter that has not happened yet (a failure, a fallback) would say "No data";
        with the zero it shows a line of zeros."""
        names = [
            "agent.questions",
            "agent.errors",
            "agent.steps",
            "agent.search_errors",
            "agent.search_fallbacks",
            "agent.tool_errors",
            "agent.limit_reached",
            "agent.tool.unknown",
            *[f"agent.tool.{spec.name}" for spec in self._tools.specs()],
        ]
        for name in names:
            self._metrics.increment(name, 0)

    def ask(self, query: AskQuery) -> Answer:
        """Run the loop and return the answer; the errors of the model go up unchanged."""
        started_at = time.monotonic()
        messages = [
            ChatMessage(role="system", content=SYSTEM_PROMPT),
            ChatMessage(role="user", content=build_user_message(query.question, self._find_documents(query.question))),
        ]
        proposed_note: str | None = None
        tool_names: list[str] = []
        steps = 0
        text = LIMIT_REACHED_TEXT

        try:
            while steps < MAX_AGENT_STEPS:
                if steps > 0 and time.monotonic() - started_at >= AGENT_TIME_BUDGET_SECONDS:
                    text = TIME_LIMIT_TEXT
                    break
                reply = self._llm_client.chat(messages, self._tools.specs())
                steps += 1
                if not reply.tool_calls:
                    text = reply.text or ""
                    break

                messages.append(ChatMessage(role="assistant", content=reply.text, tool_calls=reply.tool_calls))
                for position, call in enumerate(reply.tool_calls):
                    if position >= MAX_TOOL_CALLS_PER_STEP:
                        outcome = ToolOutcome(content='{"error": "too many tool calls at once"}', failed=True)
                    else:
                        outcome = self._run_tool(call)
                        tool_names.append(call.name)
                    if outcome.proposed_note is not None:
                        proposed_note = outcome.proposed_note
                    messages.append(ChatMessage(role="tool", content=outcome.content, tool_call_id=call.id))
        except LlmError:
            self._metrics.increment("agent.errors")
            raise

        if text in (LIMIT_REACHED_TEXT, TIME_LIMIT_TEXT):
            # the question is answered, but cut: this is a degradation that "answered" does not show
            self._metrics.increment("agent.limit_reached")

        duration_ms = (time.monotonic() - started_at) * 1000
        self._metrics.increment("agent.questions")
        self._metrics.increment("agent.steps", steps)
        self._metrics.timing("agent.duration", duration_ms)
        # only the numbers and the names of the tools: never the question, the notes or the answer
        logger.info("Question answered in %.1f ms, %d steps, tools: %s", duration_ms, steps, tool_names or "none")
        return Answer(text=text, proposed_note=proposed_note)

    def _run_tool(self, call: ToolCall) -> ToolOutcome:
        """Run one tool call and count it. The name goes into a metric only if the tool exists: the model could
        make up names, and every new name would create a new metric file."""
        known = {spec.name for spec in self._tools.specs()}
        outcome = self._tools.run(call.name, call.arguments)
        self._metrics.increment(f"agent.tool.{call.name if call.name in known else 'unknown'}")
        if outcome.failed:
            self._metrics.increment("agent.tool_errors")
        if outcome.fallback:
            self._metrics.increment("agent.search_fallbacks")
        return outcome

    def _find_documents(self, question: str) -> list[str]:
        """Pieces of the project documents that are close in meaning to the question (RAG).
        The search is a help, not a requirement: if it fails, the model answers without it (like the cache that
        falls back to the database), and the failure is counted."""
        try:
            embedding = self._embedding_client.embed_query(question)
            found = self._doc_chunks.search(embedding, DOC_CHUNKS_PER_QUESTION)
        except (LlmError, SearchError) as error:
            self._metrics.increment("agent.search_errors")
            logger.warning("Search in the documents failed, answering without it: %s", type(error).__name__)
            return []
        return [f"[{piece.source}]\n{piece.content}" for piece in found if piece.distance <= MAX_DOC_DISTANCE]
