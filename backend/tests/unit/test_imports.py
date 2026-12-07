import importlib

import pytest

MODULES_WITH_THE_REAL_DATABASE = [
    "app.repositories.db.notes_repository",
    "app.repositories.db.unit_of_work",
    "app.handlers.notes_handler",
    "app.handlers.errors",
]


@pytest.mark.parametrize("module_name", MODULES_WITH_THE_REAL_DATABASE)
def test_module_can_be_imported(module_name):
    """Modules that no other test imports must at least load without errors."""
    importlib.import_module(module_name)
