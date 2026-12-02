from collections.abc import Iterator

import psycopg
from backend.app.handlers.health_check_handler import healthcheck_database
from backend.app.handlers.health_check_handler import router as health_router
from fastapi import FastAPI

from app.config import Settings
from app.handlers.errors import register_error_handlers
from app.handlers.middleware import request_id_middleware
from app.handlers.notes_handler import get_notes_service, router
from app.logging_config import configure_logging
from app.repositories.db.health import is_database_available
from app.repositories.db.notes_repository import DbNotesRepository
from app.repositories.db.unit_of_work import DbUnitOfWork
from app.services.notes_service import NotesService

settings = Settings()
configure_logging(settings.log_level)


def provide_notes_service() -> Iterator[NotesService]:
    """Open a connection for one request, build the layers on it, close it afterwards"""
    connection = psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname=settings.postgres_db,
        user=settings.postgres_user,
        password=settings.postgres_password,
    )
    try:
        repository = DbNotesRepository(connection)
        unit_of_work = DbUnitOfWork(connection)
        yield NotesService(repository, unit_of_work)
    finally:
        connection.close()


def provide_database_healthcheck() -> bool:
    """Function to check if database is alive and healthy. If not return False."""
    return is_database_available(settings)


app = FastAPI()


register_error_handlers(app)

app.middleware("http")(request_id_middleware)

# Every time a handler asks for is get_notes_service, FastAPI calls provide_notes_service instead
# dependency_overrides - means we replace call of get_notes_service with provide_notes_service
app.dependency_overrides[get_notes_service] = provide_notes_service

# when handler calls healthcheck_database(), FastAPI calls provide_database_healthcheck() instead
app.dependency_overrides[healthcheck_database] = provide_database_healthcheck

app.include_router(router)

app.include_router(health_router)
