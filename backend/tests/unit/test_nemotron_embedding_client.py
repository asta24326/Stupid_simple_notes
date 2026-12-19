from types import SimpleNamespace

import httpx2
import pytest
from openai import APITimeoutError, OpenAIError

from app.clients.llm.nemotron_embedding_client import NemotronEmbeddingClient
from app.clients.llm.unconfigured_embedding_client import UnconfiguredEmbeddingClient
from app.config.constants import EMBEDDING_DIMENSIONS
from app.domain.errors import LlmTimeoutError, LlmUnavailableError


class FakeEmbeddings:
    """Stands in for client.embeddings: remembers the call, answers or raises as told."""

    def __init__(self, vectors: list[list[float]] | None = None, error: Exception | None = None) -> None:
        self._vectors = vectors
        self._error = error
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        vectors = self._vectors if self._vectors is not None else [[0.5] for _ in kwargs["input"]]
        return SimpleNamespace(data=[SimpleNamespace(embedding=vector) for vector in vectors])


def make_client(embeddings: FakeEmbeddings) -> NemotronEmbeddingClient:
    """Build a real client, then put a fake in place of the library client: no network in tests."""
    client = NemotronEmbeddingClient(api_key="test-key", model="test-model", timeout_seconds=5.0)
    client._client = SimpleNamespace(embeddings=embeddings)
    return client


def test_embed_documents_returns_one_vector_per_text_in_the_same_order():
    """Two texts in, two vectors out"""
    client = make_client(FakeEmbeddings(vectors=[[1.0, 0.0], [0.0, 1.0]]))

    assert client.embed_documents(["first", "second"]) == [[1.0, 0.0], [0.0, 1.0]]


def test_embed_documents_asks_for_passages_with_the_size_of_the_database_column():
    """Stored texts use input_type passage, and the vectors have the length the database column expects"""
    embeddings = FakeEmbeddings()
    client = make_client(embeddings)

    client.embed_documents(["a note"])

    (call,) = embeddings.calls
    assert call["model"] == "test-model"
    assert call["input"] == ["a note"]
    assert call["dimensions"] == EMBEDDING_DIMENSIONS
    assert call["extra_body"] == {"input_type": "passage"}


def test_embed_query_asks_for_a_query_and_returns_one_vector():
    """A question uses input_type query and comes back as a single list"""
    embeddings = FakeEmbeddings(vectors=[[0.1, 0.2]])
    client = make_client(embeddings)

    assert client.embed_query("where did I travel?") == [0.1, 0.2]
    assert embeddings.calls[0]["extra_body"] == {"input_type": "query"}


def test_a_timeout_of_the_library_becomes_our_timeout_error():
    """The library error is hidden from the layers above; the original stays as the cause"""
    library_error = APITimeoutError(request=httpx2.Request("POST", "https://example.test"))
    client = make_client(FakeEmbeddings(error=library_error))

    with pytest.raises(LlmTimeoutError) as raised:
        client.embed_query("question")

    assert raised.value.__cause__ is library_error


def test_any_other_error_of_the_library_becomes_unavailable():
    """A wrong key, a limit or a broken provider all mean the same for the caller"""
    client = make_client(FakeEmbeddings(error=OpenAIError("boom")))

    with pytest.raises(LlmUnavailableError):
        client.embed_documents(["text"])


def test_a_wrong_number_of_vectors_is_an_error():
    """The caller pairs texts and vectors by position: a different count must not pass silently"""
    client = make_client(FakeEmbeddings(vectors=[[1.0]]))

    with pytest.raises(LlmUnavailableError):
        client.embed_documents(["first", "second"])


def test_the_unconfigured_client_refuses_both_calls():
    """Without a key, nothing is sent and the caller gets our own error"""
    client = UnconfiguredEmbeddingClient()

    with pytest.raises(LlmUnavailableError):
        client.embed_documents(["text"])
    with pytest.raises(LlmUnavailableError):
        client.embed_query("question")
