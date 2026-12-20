import random
from datetime import datetime, timedelta

from app.services.seeding_service import SPREAD_DAYS, SeedingService
from tests.fakes import FakeNotesSeedRepository

NOW = datetime(2026, 12, 20, 12, 0)
TEXTS = [f"Note {number}\n\nText of note {number}" for number in range(30)]


def seed(repository: FakeNotesSeedRepository, count: int, always: bool = False, texts: list[str] = TEXTS):
    return SeedingService(repository).seed(texts, count, always=always, now=NOW, rng=random.Random(1))


def test_seed_fills_an_empty_table_with_the_asked_number_of_different_notes():
    """A new machine: the table is empty, so the notes are put in, none of them twice"""
    repository = FakeNotesSeedRepository()

    report = seed(repository, 20)

    assert report.inserted == 20
    texts = [text for text, _ in repository.inserted]
    assert len(set(texts)) == 20
    assert TEXTS[0] in texts


def test_seed_does_nothing_when_the_table_already_has_notes():
    """The data of a real user is never mixed with demo data: the seeder is safe to run at every start"""
    repository = FakeNotesSeedRepository(existing=3)

    report = seed(repository, 20)

    assert report.inserted == 0
    assert report.skipped_reason == "the table already has notes"
    assert repository.inserted == []


def test_seed_with_always_adds_the_notes_to_a_table_that_has_notes():
    """The explicit wish of the owner: add them anyway"""
    repository = FakeNotesSeedRepository(existing=3)

    assert seed(repository, 5, always=True).inserted == 5


def test_a_second_run_adds_nothing():
    """The table is not empty after the first run: running the seeder twice does not double the data"""
    repository = FakeNotesSeedRepository()

    seed(repository, 10)
    second = seed(repository, 10)

    assert second.inserted == 0
    assert len(repository.inserted) == 10


def test_seed_with_a_count_of_zero_does_nothing():
    """The default of the setting: no demo data unless it was asked for"""
    repository = FakeNotesSeedRepository()

    assert seed(repository, 0).skipped_reason == "the count is 0"
    assert repository.inserted == []


def test_seed_cannot_create_more_notes_than_there_are_texts():
    """A count above the size of the set gives the whole set"""
    repository = FakeNotesSeedRepository()

    assert seed(repository, 1000).inserted == len(TEXTS)


def test_seeded_notes_have_ascending_times_in_the_past_spread_over_days():
    """The last inserted note is the newest, and the list shows different dates, not one day"""
    repository = FakeNotesSeedRepository()

    seed(repository, 25)

    times = [created_at for _, created_at in repository.inserted]
    assert times == sorted(times)
    assert all(NOW - timedelta(days=SPREAD_DAYS) <= time < NOW for time in times)
    assert len({time.date() for time in times}) > 5


def test_seed_without_texts_does_nothing():
    """An empty set of texts (a wrong folder) must not break the start"""
    repository = FakeNotesSeedRepository()

    assert seed(repository, 5, texts=[]).skipped_reason == "there are no texts"
