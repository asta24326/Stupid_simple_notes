from openai import APITimeoutError, OpenAI, OpenAIError

from app.errors import LlmTimeoutError, LlmUnavailableError
from app.llm.llm_client_interface import LlmClientInterface

NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"

# Enough for an answer about notes; the model must not write endlessly
MAX_ANSWER_TOKENS = 1024


class NemotronClient(LlmClientInterface):
    """Asks the NVIDIA API (OpenAI-compatible). Every failure of the library becomes one of our own errors."""

    def __init__(self, api_key: str, model: str, timeout_seconds: float) -> None:
        """Open a client for the provider; nothing is sent until the first question."""

        # max_retries=0: the library must not repeat a failed request on its own
        # otherwise one question could wait several timeouts in a row and hold a thread
        self._client = OpenAI(
            base_url=NVIDIA_BASE_URL,
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=0,
        )
        self._model = model

    def ask_llm(self, question: str) -> str:
        """Send the question and return the text; raise LlmTimeoutError or LlmUnavailableError."""

        try:
            completion = self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": question}],
                max_tokens=MAX_ANSWER_TOKENS,
                # no "thinking": the answer comes about 3 times faster and costs fewer tokens
                extra_body={"chat_template_kwargs": {"enable_thinking": False}},
            )
        except APITimeoutError as error:
            raise LlmTimeoutError("The model did not answer in time") from error
        except OpenAIError as error:
            raise LlmUnavailableError("The model cannot answer") from error

        text = completion.choices[0].message.content
        if not text:
            raise LlmUnavailableError("The model returned no text")
        return text
