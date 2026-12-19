from app.services.docs_indexing_service import EMBEDDING_BATCH_SIZE, DocsIndexingService
from tests.fakes import FakeDocChunksRepository, FakeEmbeddingClient

DOCUMENT = "## One\n\nFirst topic.\n\n## Two\n\nSecond topic."


def make_service() -> tuple[DocsIndexingService, FakeEmbeddingClient, FakeDocChunksRepository]:
    embedding_client = FakeEmbeddingClient()
    repository = FakeDocChunksRepository()
    return DocsIndexingService(embedding_client, repository), embedding_client, repository


def test_a_new_document_is_cut_embedded_and_stored():
    """Every piece is embedded once and saved under the name of its document"""
    service, embedding_client, repository = make_service()

    report = service.index({"README.md": DOCUMENT})

    assert (report.embedded, report.unchanged) == (2, 0)
    assert embedding_client.documents_calls == [["## One\nFirst topic.", "## Two\nSecond topic."]]
    assert sorted(repository.chunks) == [("README.md", 0), ("README.md", 1)]


def test_a_second_run_with_the_same_text_embeds_nothing():
    """An unchanged piece keeps its embedding: the second run costs no request to the model"""
    service, embedding_client, _ = make_service()
    service.index({"README.md": DOCUMENT})
    embedding_client.documents_calls.clear()

    report = service.index({"README.md": DOCUMENT})

    assert (report.embedded, report.unchanged) == (0, 2)
    assert embedding_client.documents_calls == []


def test_only_the_changed_piece_is_embedded_again():
    """One topic changed: one piece goes to the model"""
    service, embedding_client, _ = make_service()
    service.index({"README.md": DOCUMENT})
    embedding_client.documents_calls.clear()

    report = service.index({"README.md": DOCUMENT.replace("Second topic.", "A new second topic.")})

    assert (report.embedded, report.unchanged) == (1, 1)
    assert embedding_client.documents_calls == [["## Two\nA new second topic."]]


def test_pieces_of_a_shorter_or_removed_document_are_deleted():
    """The index must not keep what the documents no longer say"""
    service, _, repository = make_service()
    service.index({"README.md": DOCUMENT, "docs/old.md": "## Old\n\nGone."})

    service.index({"README.md": "## One\n\nFirst topic."})

    assert sorted(repository.chunks) == [("README.md", 0)]


def test_many_pieces_go_to_the_model_in_batches():
    """One request carries at most EMBEDDING_BATCH_SIZE pieces"""
    service, embedding_client, _ = make_service()
    text = "\n\n".join(f"## Topic {number}\n\nText {number}." for number in range(EMBEDDING_BATCH_SIZE + 3))

    service.index({"README.md": text})

    assert [len(call) for call in embedding_client.documents_calls] == [EMBEDDING_BATCH_SIZE, 3]
