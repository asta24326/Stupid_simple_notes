import logging

import psycopg

from app.config import Settings

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT_SECONDS = 2
# healthcheck in docker compose waits for 3 secs, so we should response faster
# otherwise docker compose will see timeout instead of handled 503 error


def is_database_available(settings: Settings) -> bool:
    """Open a connection and run the simplest query; False if anything goes wrong."""
    try:
        with psycopg.connect(
            host=settings.postgres_host,
            port=settings.postgres_port,
            dbname=settings.postgres_db,
            user=settings.postgres_user,
            password=settings.postgres_password,
            connect_timeout=CONNECT_TIMEOUT_SECONDS,
        ) as connection:
            connection.execute("SELECT 1")
    except psycopg.Error as error:
        logger.warning("Database health check failed: %s", error)
        return False
    return True
