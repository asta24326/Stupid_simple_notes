"""Fill an empty database with demo notes: python -m app.seed [--count N] [--always]

A one-shot job like the migrations: Compose runs it at every start, and it does something only when
SEED_NOTES_COUNT is set (more than 0) and the table has no notes yet, so a new machine gets the same demo data and a
machine with real notes is left alone. The texts are the same as those of the imitated users (scripts/demo_notes*.py,
mounted into the container as /scripts, see DEMO_NOTES_DIRECTORY).

The notes get their embeddings from the background job of the app, a few seconds after the start."""

import argparse
import importlib
import logging
import os
import sys

from psycopg_pool import ConnectionPool

from app.config.settings import Settings
from app.repositories.db.notes_seed_repository import DbNotesSeedRepository
from app.services.seeding_service import SeedingService

logger = logging.getLogger("seed")


def load_texts(directory: str) -> list[str]:
    """All demo notes: the hand-written ones first (the first of them must stay the first), then the other ones."""
    sys.path.insert(0, directory)
    return importlib.import_module("demo_notes").NOTES + importlib.import_module("demo_notes_more").NOTES_MORE


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Fill an empty database with demo notes.")
    parser.add_argument("--count", type=int, default=None, help="how many notes (default: SEED_NOTES_COUNT, 0 = none)")
    parser.add_argument("--always", action="store_true", help="add the notes even if the table already has notes")
    arguments = parser.parse_args()
    count = arguments.count if arguments.count is not None else int(os.environ.get("SEED_NOTES_COUNT", "0"))
    if count <= 0:
        logger.info("SEED_NOTES_COUNT is 0: no demo notes")
        return 0

    settings = Settings()
    pool = ConnectionPool(
        kwargs={
            "host": settings.postgres_host,
            "port": settings.postgres_port,
            "dbname": settings.postgres_db,
            "user": settings.postgres_user,
            "password": settings.postgres_password,
        },
        min_size=1,
        max_size=1,
    )
    try:
        texts = load_texts(os.environ.get("DEMO_NOTES_DIRECTORY", "/scripts"))
        report = SeedingService(DbNotesSeedRepository(pool)).seed(texts, count, always=arguments.always)
    finally:
        pool.close()

    if report.skipped_reason:
        logger.info("No demo notes added: %s", report.skipped_reason)
    else:
        logger.info("Done: %d demo notes added", report.inserted)
    return 0


if __name__ == "__main__":
    sys.exit(main())
