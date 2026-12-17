import ast
from pathlib import Path

import pytest

APP_DIRECTORY = Path(__file__).resolve().parents[2] / "app"

# Which packages of `app` each package may import (besides itself). The direction is
# handlers -> services -> repositories -> domain: a lower layer never imports a higher one.
ALLOWED_IMPORTS: dict[str, set[str]] = {
    "domain": set(),
    "config": set(),
    "observability": {"config"},
    "clients": {"config", "domain"},
    "repositories": {"config", "domain", "observability"},
    "services": {"clients", "config", "domain", "observability", "repositories"},
    "handlers": {"config", "domain", "services"},
    "middleware": {"config", "handlers", "observability"},
}


def imported_packages(source: str) -> set[str]:
    """Names of the packages of `app` that the source imports: `from app.services.x import y` gives {"services"}."""
    packages = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("app."):
            packages.add(node.module.split(".")[1])
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("app."):
                    packages.add(alias.name.split(".")[1])
    return packages


def find_violations(package: str, source: str) -> list[str]:
    """Imports of `source` (a file of the given package) that the layer rules do not allow."""
    allowed = ALLOWED_IMPORTS[package] | {package}
    return sorted(imported_packages(source) - allowed)


def test_real_code_follows_the_layer_rules():
    """Every file of every layer imports only what its layer may import."""
    violations = []
    for package in ALLOWED_IMPORTS:
        for path in (APP_DIRECTORY / package).rglob("*.py"):
            for forbidden in find_violations(package, path.read_text()):
                violations.append(f"{path.relative_to(APP_DIRECTORY)} imports app.{forbidden}")

    assert violations == []


@pytest.mark.parametrize(
    ("package", "source", "expected"),
    [
        ("services", "from app.handlers.schemas import NoteOut", ["handlers"]),
        ("repositories", "from app.services.notes_service import NotesService", ["services"]),
        ("domain", "import app.repositories.notes_repository_interface", ["repositories"]),
        ("handlers", "from app.repositories.db.notes_repository import DbNotesRepository", ["repositories"]),
        ("services", "from app.repositories.notes_repository_interface import NotesRepositoryInterface", []),
    ],
)
def test_the_rules_catch_an_import_in_the_wrong_direction(package, source, expected):
    """The check itself works: an upward or a skipping import is found, an allowed one is not."""
    assert find_violations(package, source) == expected
