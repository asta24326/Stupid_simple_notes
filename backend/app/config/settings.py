# Application configuration: at startup, compares keys and values from .env and
# environment variables against the expected Settings contract (validates required
# fields, coerces types, and checks allowed values via Pydantic).
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Applications settings, read once from the environment at startup"""

    postgres_db: str
    postgres_user: str
    postgres_password: str
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    redis_host: str = "localhost"
    redis_port: int = 6379
    cache_ttl_seconds: int = 60
    redis_timeout_seconds: float = 0.2

    # StatsD receives the metrics over UDP; in Compose the host is the graphite service
    statsd_host: str = "localhost"
    statsd_port: int = 8125

    # Error tracking: an empty DSN means "do nothing" (the app does not need the tracker)
    sentry_dsn: str = ""
    sentry_environment: str = "local"
    sentry_release: str = ""

    # Language model (the note assistant): an empty means "assistant off"
    nvidia_api_key: str = ""
    llm_model: str = "nvidia/nemotron-3.5-lightning-30b-a3b"
    # A request to a model takes seconds: after this time we stop waiting and answer with an error
    llm_timeout_seconds: float = 20.0

    # Model that turns a text into an embedding (the search by meaning); it uses the same key as the assistant
    embedding_model: str = "nvidia/nemotron-3.5-embed-1b"

    # An embedding is a short call (about 0.5 s) and the search is a help, so a hanging call must not hold a question
    # for the whole LLM_TIMEOUT_SECONDS: after this time the search gives up and the fallback takes over
    embedding_timeout_seconds: float = 5.0

    # How often the background job looks for notes without an embedding (seconds)
    notes_embedding_interval_seconds: float = 10.0

    # Demo for reviewers: when true, the route POST /api/demo/fail exists and raises one of our real errors
    # on purpose, so the dashboard and the error tracker have something to show. Off everywhere else.
    demo_endpoints_enabled: bool = False

    # Where to read variables from (.env one level up) and how to handle unknown keys:
    # extra="ignore" silently ignores variables not defined on Settings.
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")

    # Logging level: only the listed strings are allowed (case-sensitive),
    # defaulting to "INFO".
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Connection pool: min_size connections stay open, up to max_size under load;
    # a request waits at most timeout seconds for a free connection.
    postgres_pool_min_size: int = 2
    postgres_pool_max_size: int = 10
    postgres_pool_timeout_seconds: float = 2.0

    # How often the number of notes is counted and sent as a gauge
    notes_count_interval_seconds: float = 3600.0
