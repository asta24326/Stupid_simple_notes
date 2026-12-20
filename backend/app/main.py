import threading
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from psycopg_pool import ConnectionPool, PoolTimeout
from redis import Redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from app.clients.llm.embedding_client_interface import EmbeddingClientInterface
from app.clients.llm.llm_client_interface import LlmClientInterface
from app.clients.llm.nemotron_client import NemotronClient
from app.clients.llm.nemotron_embedding_client import NemotronEmbeddingClient
from app.clients.llm.unconfigured_embedding_client import UnconfiguredEmbeddingClient
from app.clients.llm.unconfigured_llm_client import UnconfiguredLlmClient
from app.config.settings import Settings
from app.domain.errors import DatabaseBusyError, DatabaseUnreachableError
from app.handlers.agent_handler import get_agent_service
from app.handlers.agent_handler import router as agent_router
from app.handlers.demo_handler import router as demo_router
from app.handlers.errors import register_error_handlers
from app.handlers.health_check_handler import healthcheck_database
from app.handlers.health_check_handler import router as health_router
from app.handlers.notes_handler import get_notes_service, router
from app.middleware.metrics import make_metrics_middleware
from app.middleware.request_id import request_id_middleware
from app.observability.logging_config import configure_logging
from app.observability.metrics.statsd_metrics import StatsdMetrics
from app.observability.sentry_setup import init_sentry
from app.repositories.cache.cache_invalidation_unit_of_work import CacheInvalidationUnitOfWork
from app.repositories.cache.invalidation_list import InvalidationList
from app.repositories.cache.redis_cache import RedisCache
from app.repositories.cached_notes_repository import CachedNotesRepository
from app.repositories.db.doc_chunks_repository import DbDocChunksRepository
from app.repositories.db.health import is_database_available
from app.repositories.db.note_embeddings_repository import DbNoteEmbeddingsRepository
from app.repositories.db.notes_reader_repository import DbNotesReaderRepository
from app.repositories.db.notes_repository import DbNotesRepository
from app.repositories.db.notes_total import report_notes_total_forever
from app.repositories.db.unit_of_work import DbUnitOfWork
from app.services.agent_service import AgentService
from app.services.agent_tools import AgentTools
from app.services.note_embedding_service import NoteEmbeddingService, embed_notes_forever
from app.services.notes_service import NotesService

settings = Settings()
configure_logging(settings.log_level)
init_sentry(settings.sentry_dsn, settings.sentry_environment, settings.sentry_release)

# One metrics client for the whole app: one UDP socket and one background thread
metrics = StatsdMetrics(settings.statsd_host, settings.statsd_port)

# One client for the whole app: it keeps its own pool of connections and reuses them.
# It does not connect on creation, so the app starts even if Redis is down.
redis_client = Redis(
    host=settings.redis_host,
    port=settings.redis_port,
    decode_responses=True,  # return str, not bytes: CacheInterface promises str
    # short timeouts: a slow Redis must not make requests slow, the cache is only an accelerator
    socket_connect_timeout=settings.redis_timeout_seconds,
    socket_timeout=settings.redis_timeout_seconds,
    retry=Retry(NoBackoff(), 0),  # no retries: if the cache fails, go to database at once
)
cache = RedisCache(redis_client, metrics)

# One pool for the whole app. open=False: creating the object connects to nothing;
# the lifespan below opens it at startup and closes it at shutdown.
pool = ConnectionPool(
    kwargs={
        "host": settings.postgres_host,
        "port": settings.postgres_port,
        "dbname": settings.postgres_db,
        "user": settings.postgres_user,
        "password": settings.postgres_password,
    },
    min_size=settings.postgres_pool_min_size,
    max_size=settings.postgres_pool_max_size,
    timeout=settings.postgres_pool_timeout_seconds,
    open=False,
)

# One client for the whole app (like Redis): it keeps its own connections. Without a key the app
# still starts; the assistant then answers 503 "not configured" instead of crashing at startup.
llm_client: LlmClientInterface
if settings.nvidia_api_key:
    llm_client = NemotronClient(settings.nvidia_api_key, settings.llm_model, settings.llm_timeout_seconds)
else:
    llm_client = UnconfiguredLlmClient()
embedding_client: EmbeddingClientInterface
if settings.nvidia_api_key:
    embedding_client = NemotronEmbeddingClient(
        settings.nvidia_api_key, settings.embedding_model, settings.embedding_timeout_seconds
    )
else:
    embedding_client = UnconfiguredEmbeddingClient()
note_embeddings = DbNoteEmbeddingsRepository(pool)
agent_tools = AgentTools(embedding_client, note_embeddings, DbNotesReaderRepository(pool))
agent_service = AgentService(llm_client, metrics, embedding_client, DbDocChunksRepository(pool), agent_tools)
note_embedding_service = NoteEmbeddingService(embedding_client, note_embeddings, metrics)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Open the pool, start counting and embedding notes at startup; stop them at shutdown."""
    pool.open()
    # register the counter with 0: the panel "Cache fallback" shows zeros, not "No data", while Redis is fine
    metrics.increment("cache.fallback", 0)
    agent_service.register_metrics()
    note_embedding_service.register_metrics()
    stop_reporting = threading.Event()
    reporter = threading.Thread(
        target=report_notes_total_forever,
        args=(pool, metrics, settings.notes_count_interval_seconds, stop_reporting),
        daemon=True,
    )
    reporter.start()
    # the job that gives embeddings to notes: only with a key, otherwise it would fail every round
    embedder: threading.Thread | None = None
    if settings.nvidia_api_key:
        embedder = threading.Thread(
            target=embed_notes_forever,
            args=(note_embedding_service, settings.notes_embedding_interval_seconds, stop_reporting),
            daemon=True,
        )
        embedder.start()
    try:
        yield
    finally:
        # stop the jobs first: they use the pool, which is closed right after
        stop_reporting.set()
        reporter.join()
        if embedder is not None:
            embedder.join()
        pool.close()


def provide_notes_service() -> Iterator[NotesService]:
    """Borrow a connection from the pool for one request, build the layers on it, return it afterwards"""
    try:
        connection = pool.getconn()
    except PoolTimeout as error:
        # all connections are open but busy: overload; fewer than the maximum: the pool cannot open more
        if pool.get_stats()["pool_size"] >= pool.max_size:
            raise DatabaseBusyError("No free database connection") from error
        raise DatabaseUnreachableError("Cannot open database connections") from error

    try:
        invalidation_list = InvalidationList()
        repository = CachedNotesRepository(
            DbNotesRepository(connection), cache, settings.cache_ttl_seconds, invalidation_list, metrics
        )
        unit_of_work = CacheInvalidationUnitOfWork(DbUnitOfWork(connection), cache, invalidation_list)
        yield NotesService(repository, unit_of_work, metrics)
    finally:
        connection.rollback()
        pool.putconn(connection)


def provide_agent_service() -> AgentService:
    """The service has no state and holds no connection, so one instance serves all requests."""
    return agent_service


def provide_database_healthcheck() -> bool:
    """Function to check if database is alive and healthy. If not return False."""
    return is_database_available(settings)


app = FastAPI(lifespan=lifespan)


register_error_handlers(app)

app.middleware("http")(request_id_middleware)
# registered last = runs first (outermost), so it also sees the 500 answers
app.middleware("http")(make_metrics_middleware(metrics))

# Every time a handler asks for is get_notes_service, FastAPI calls provide_notes_service instead
# dependency_overrides - means we replace call of get_notes_service with provide_notes_service
app.dependency_overrides[get_notes_service] = provide_notes_service

# the same for the assistant: get_agent_service is replaced with provide_agent_service
app.dependency_overrides[get_agent_service] = provide_agent_service

# when handler calls healthcheck_database(), FastAPI calls provide_database_healthcheck() instead
app.dependency_overrides[healthcheck_database] = provide_database_healthcheck

app.include_router(router)

app.include_router(health_router)

app.include_router(agent_router)

# The route of controlled failures for the demo: only when it is switched on (see Settings)
if settings.demo_endpoints_enabled:
    app.include_router(demo_router)
