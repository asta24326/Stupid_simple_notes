"""Read the project documents and (re)build their search index: python -m app.index_docs

A one-shot job like the migrations: Compose runs it at start, and the app starts after it. It needs the key of the
embedding model; without a key, or when the model cannot answer, it only writes this to the log and exits with 0:
the assistant works without the documents, and the stack must still start. A piece that did not change is not sent
to the model again, so a repeated run costs nothing."""

import logging
import os
import sys
from pathlib import Path

from psycopg_pool import ConnectionPool

from app.clients.llm.nemotron_embedding_client import NemotronEmbeddingClient
from app.config.settings import Settings
from app.domain.errors import LlmError
from app.repositories.db.doc_chunks_repository import DbDocChunksRepository
from app.services.docs_indexing_service import DocsIndexingService

logger = logging.getLogger("index_docs")


def read_documents(project_directory: Path) -> dict[str, str]:
    """README.md and docs/*.md as {name: text}; the names are relative to the project directory."""
    files = [project_directory / "README.md", *sorted((project_directory / "docs").glob("*.md"))]
    return {
        str(file.relative_to(project_directory)): file.read_text(encoding="utf-8") for file in files if file.exists()
    }


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    settings = Settings()
    if not settings.nvidia_api_key:
        logger.info("NVIDIA_API_KEY is empty: the documents are not indexed")
        return 0

    documents = read_documents(Path(os.environ.get("DOCS_DIRECTORY", "/srv/project")))
    if not documents:
        logger.error("No documents found")
        return 1

    pool = ConnectionPool(
        kwargs={
            "host": settings.postgres_host,
            "port": settings.postgres_port,
            "dbname": settings.postgres_db,
            "user": settings.postgres_user,
            "password": settings.postgres_password,
        },
        min_size=1,
        max_size=2,
    )
    try:
        client = NemotronEmbeddingClient(settings.nvidia_api_key, settings.embedding_model, timeout_seconds=30.0)
        report = DocsIndexingService(client, DbDocChunksRepository(pool)).index(documents)
    except LlmError as error:
        logger.error("Indexing stopped, the assistant will answer without the documents: %s", error)
        return 0
    finally:
        pool.close()
    logger.info("Done: %d pieces embedded, %d unchanged", report.embedded, report.unchanged)
    return 0


if __name__ == "__main__":
    sys.exit(main())
