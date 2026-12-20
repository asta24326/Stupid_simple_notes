import logging
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.repositories.notes_seed_repository_interface import NotesSeedRepositoryInterface

logger = logging.getLogger(__name__)

# The seeded notes get creation times spread over this many days, so the list shows different dates, like a real one
SPREAD_DAYS = 30


@dataclass(frozen=True)
class SeedReport:
    """What a run of the seeder did."""

    inserted: int
    skipped_reason: str | None = None


class SeedingService:
    """Fills an empty database with demo notes (a "seeder": the data that a new machine needs to show the product).

    By default it does nothing when the table already holds notes, so it is safe to run at every start of the stack:
    the data of a real user is never mixed with demo data. `always=True` adds the notes anyway."""

    def __init__(self, repository: NotesSeedRepositoryInterface) -> None:
        """Take the storage from outside (dependency injection)."""
        self._repository = repository

    def seed(
        self,
        texts: list[str],
        count: int,
        always: bool = False,
        now: datetime | None = None,
        rng: random.Random | None = None,
    ) -> SeedReport:
        """Insert `count` different notes chosen from `texts` (the first text is always among them; if there are
        fewer texts than `count`, all of them are used). now and rng are parameters for the tests."""
        if count <= 0:
            return SeedReport(inserted=0, skipped_reason="the count is 0")
        if not texts:
            return SeedReport(inserted=0, skipped_reason="there are no texts")
        if not always and self._repository.has_notes():
            return SeedReport(inserted=0, skipped_reason="the table already has notes")

        rng = rng or random.Random()
        now = now or datetime.now(UTC).replace(
            tzinfo=None
        )  # the column has no time zone: UTC as the database writes it

        chosen = [texts[0]] + rng.sample(texts[1:], min(count - 1, len(texts) - 1))
        rng.shuffle(chosen)
        # ascending times: the note inserted last is the newest, as the id (the list shows the newest first)
        times = sorted(now - timedelta(seconds=rng.uniform(60, SPREAD_DAYS * 24 * 3600)) for _ in chosen)

        inserted = self._repository.insert_notes(list(zip(chosen, times, strict=True)))
        logger.info("Seeded %d notes", inserted)
        return SeedReport(inserted=inserted)
