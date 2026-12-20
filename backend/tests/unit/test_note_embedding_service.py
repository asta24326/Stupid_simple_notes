import threading

import pytest

from app.domain.errors import LlmUnavailableError
from app.domain.note_text import NoteText
from app.services.note_embedding_service import NOTES_PER_ROUND, NoteEmbeddingService, embed_notes_forever
from tests.fakes import FakeEmbeddingClient, FakeMetrics, FakeNoteEmbeddingsRepository


def make_service(
    pending: list[NoteText], embedding_client: FakeEmbeddingClient | None = None
) -> tuple[NoteEmbeddingService, FakeNoteEmbeddingsRepository, FakeMetrics]:
    repository = FakeNoteEmbeddingsRepository(pending=pending)
    metrics = FakeMetrics()
    return NoteEmbeddingService(embedding_client or FakeEmbeddingClient(), repository, metrics), repository, metrics


def test_a_round_embeds_the_waiting_notes_and_counts_them():
    """Every waiting note gets its embedding, and the number is reported"""
    service, repository, metrics = make_service([NoteText(1, "Lisbon trip"), NoteText(2, "Pasta")])

    saved = service.embed_pending_notes()

    assert saved == 2
    assert sorted(repository.saved) == [1, 2]
    assert repository.pending == []
    assert metrics.increments == ["embeddings.notes"]


def test_a_round_without_waiting_notes_does_not_call_the_model():
    """Nothing to do costs nothing"""
    embedding_client = FakeEmbeddingClient()
    service, _, metrics = make_service([], embedding_client)

    assert service.embed_pending_notes() == 0
    assert embedding_client.documents_calls == []
    assert metrics.increments == []


def test_a_note_changed_during_the_round_stays_waiting_for_the_next_one():
    """The embedding of the old text must not be saved for the new text"""
    service, repository, _ = make_service([NoteText(1, "old text")])
    repository.changed_meanwhile.add(1)

    assert service.embed_pending_notes() == 0
    assert repository.saved == {}
    assert [note.id for note in repository.pending] == [1]


def test_one_round_takes_at_most_the_batch_size():
    """A big backlog is worked off round by round, not in one huge request"""
    embedding_client = FakeEmbeddingClient()
    service, _, _ = make_service([NoteText(i, f"note {i}") for i in range(NOTES_PER_ROUND + 5)], embedding_client)

    service.embed_pending_notes()

    assert len(embedding_client.documents_calls[0]) == NOTES_PER_ROUND


def test_the_loop_survives_a_failing_round_and_counts_it():
    """A failure is counted, the loop goes on, and the job still stops when asked"""
    service, _, metrics = make_service([NoteText(1, "text")], FakeEmbeddingClient(error=LlmUnavailableError("down")))
    stop = threading.Event()

    def stop_after_two_rounds() -> None:
        while metrics.increments.count("embeddings.errors") < 2:
            stop.wait(0.01)
        stop.set()

    watcher = threading.Thread(target=stop_after_two_rounds)
    watcher.start()
    embed_notes_forever(service, 0.01, stop)
    watcher.join()

    assert metrics.increments.count("embeddings.errors") >= 2


@pytest.mark.parametrize("already_stopped", [True])
def test_the_loop_does_nothing_when_it_is_stopped_at_once(already_stopped):
    """Stop before the first wait: no round runs"""
    service, repository, _ = make_service([NoteText(1, "text")])
    stop = threading.Event()
    stop.set()

    embed_notes_forever(service, 10, stop)

    assert repository.saved == {}


def test_register_metrics_sends_a_zero_for_both_counters():
    """The panel of the job shows zeros before the first note is embedded"""
    service, _, metrics = make_service([])

    service.register_metrics()

    assert metrics.registered == ["embeddings.notes", "embeddings.errors"]
