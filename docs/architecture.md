# Architecture

Layered backend: **handler → service → repository interface → (cache →) DB repository → PostgreSQL**.
Each layer knows only about the layer below it, never the other way round.

```
Client
  │  HTTP
  ▼
Handler (FastAPI routes, schemas, error mapping, middleware)
  │  calls
  ▼
Service (business rules, transaction boundary)
  │  depends on the interface, not on Postgres or Redis
  ▼
NotesRepositoryInterface (abstract interface)
  ▲  implemented by
  │
CachedNotesRepository ──► CacheInterface ◄── RedisCache ──► Redis
  │  on a miss asks the repository it wraps
  ▼
DbNotesRepository (SQL, psycopg)  ──►  PostgreSQL
```

Service depends on the **interface** (Dependency Inversion), so tests can plug in
`FakeNotesRepository` and run without a database. `CachedNotesRepository` has the same interface as
the database repository (a decorator), so the service does not know that a cache exists.

## Layers

### Handler (transport layer)
- **Files:** `backend/app/handlers/notes_handler.py`, `agent_handler.py`, `health_check_handler.py`, `mappers.py`; `demo_handler.py` (the route of errors on purpose for the demo, registered only when `DEMO_ENDPOINTS_ENABLED` is true, see [deploy.md](deploy.md))
- **Does:** receives the HTTP request, gets already validated data, builds the request object of the service (`CreateNoteCommand(text=body.text)`), calls the service, turns the result into an API schema (`note_to_out`) and returns status code and body.
- **Must not:** contain business rules, SQL, or decide transaction boundaries.
- **Rule of thumb:** a route function is a few lines: call the service, return the result.

### Schemas (DTO = Data Transfer Object)
- **Files:** `backend/app/handlers/schemas.py`
- **Does:** describes the shape of data at the API border: types, `min_length`, `max_length`, `ge`/`le`. The limits come from `backend/app/config/constants.py`.
- **Must not:** know anything about the database.

### Error mapping
- **Files:** `backend/app/handlers/errors.py`
- **Does:** translates domain errors into HTTP responses (`NoteNotFoundError` → 404, empty/too long text → 400, validation → 422, unexpected → 500), `DatabaseBusyError` (the pool is full) and `DatabaseUnreachableError` (the pool cannot open connections) → 503, keeps one response format `{"detail": ...}`, logs client errors as WARNING and unexpected errors as ERROR with a traceback. The three handlers for 500 and the two 503 also report the error to the tracker (`sentry_sdk.capture_exception`); 4xx are never reported.
- **Must not:** invent new business rules.

### Middleware
- **Files:** `backend/app/middleware/request_id.py` (request id and log line), `backend/app/middleware/metrics.py` (metrics)
- **Does:** cross-cutting work for every request: creates `request_id` (stored in a `ContextVar` and set as a tag of the error tracker), logs the request, returns the id to the client; counts the request and measures its duration under the route template. The metrics middleware is registered last, so it is the outermost and also sees the `500` answers.
- **Must not:** know about specific endpoints.

### Metrics
- **Files:** `backend/app/observability/metrics/metrics_interface.py` (contract), `backend/app/observability/metrics/statsd_metrics.py`
- **Does:** sends counters, timers and gauges to StatsD over UDP. One object is created in `main.py` and given to the middleware, the service, the cached repository and the Redis cache. A background thread (`notes_total.py`, started by the `lifespan`) counts the notes with `count_notes` and sends the gauge `notes.total`. See [metrics.md](metrics.md).
- **Must not:** wait or raise because of the network.

### Error tracking
- **Files:** `backend/app/observability/sentry_setup.py`, the calls in `backend/app/handlers/errors.py`
- **Does:** `init_sentry` starts the SDK once, at import of `main.py`, and does nothing without a DSN. The privacy options and the `before_send` filter keep the note text, the body, the cookies and secret headers out of every event. The SDK does not turn log lines into events: a card exists only where a handler calls `capture_exception`. See [error-tracking.md](error-tracking.md).
- **Must not:** wait or raise because of the tracker; send anything about a 4xx.

### Health check
- **Files:** route `backend/app/handlers/health.py`, check `backend/app/repositories/db/health.py`
- **Does:** `GET /api/health` answers whether the app can reach the database. The check opens its own connection (2 seconds timeout) and runs `SELECT 1`; it returns `True` / `False` and writes a `WARNING` on failure. The route turns `True` into `200` and `False` into `503` with `{"detail": ...}`.
- **Runs only when called:** nothing watches the database in the background. In the Docker stack the container healthcheck calls it every 10 seconds.
- **Must not:** send the reason of a failure to the client (it goes to the log only).

### Application assembly (`main.py`)
- **Files:** `backend/app/main.py`
- **Does:** the only place that knows all parts. It creates `Settings`, the metrics client, the Redis client, the connection pool and the app (the pool is opened and closed by the `lifespan` function), registers error handlers and middleware, replaces the empty providers of the handlers with real ones (`get_notes_service` → `provide_notes_service`, `healthcheck_database` → `provide_database_healthcheck`) through `dependency_overrides`, and includes the routers. `provide_notes_service` borrows a connection from the pool for one request, builds the layers on it and gives it back.
- **Must not:** contain business rules. Tests build their own small app and replace the same providers with fakes.

### Service (business layer)
- **Files:** `backend/app/services/notes_service.py`, `agent_service.py`, `models.py`
- **Does:**
  - takes **one request object per operation** (`models.py`: `CreateNoteCommand`, `UpdateNoteCommand`, `DeleteNoteCommand`, `DeleteNotesCommand`, `GetNoteQuery`, `ListNotesQuery`, `AskQuery`; a command changes data, a query reads) and returns the entity `Note` or `Answer`; the objects are frozen dataclasses with no logic;
  - business rules (text is not empty, note must exist, batch size, duplicates);
  - raises domain errors (`NoteNotFoundError`, validation errors);
  - owns the **transaction boundary** with `with self._unit_of_work:`;
  - logs business events (`Note created id=...`) without user data;
  - counts created, updated and deleted notes after the commit.
- **Must not:** know about HTTP (status codes, `Request`) or SQL.

### Repository interface
- **Files:** `backend/app/repositories/notes_repository_interface.py`
- **Does:** the contract: which storage operations exist and what they return.
- **Returns facts, not decisions:** `None`, `bool`, list of ids.
- **Must not:** contain implementation.

### DB repository (data access layer)
- **Files:** `backend/app/repositories/db/notes_repository.py`
- **Does:** SQL with psycopg, mapping rows to `Note`, soft delete filter `deleted_at IS NULL`, batch operations in one query (`id = ANY(%s)`).
- **Must not:** raise domain errors, call `commit`, or know about HTTP.

### Cached repository (cache layer)
- **Files:** `backend/app/repositories/cached_notes_repository.py`
- **Does:** implements the same interface as the DB repository and wraps it. Reads go through the cache (cache-aside): look in the cache, on a miss read the wrapped repository and store the answer. Writes go to the wrapped repository and only **plan** which cache entries become stale.
- **Must not:** contain SQL or Redis calls (it talks to the `CacheInterface`), clear the cache before the commit, or raise because of the cache.

### Cache contract and Redis cache
- **Files:** `backend/app/repositories/cache/cache_interface.py`, `backend/app/repositories/cache/redis_cache.py`
- **Does:** `CacheInterface` is the contract (`get`, `set` with a lifetime, `delete`, `increment`, all on strings). `RedisCache` implements it with the `redis` client and **never raises**: a Redis error is logged as `WARNING` and looks like a miss (`None`).
- **Must not:** know about notes.

### Invalidation list and cache unit of work
- **Files:** `backend/app/repositories/cache/invalidation_list.py`, `backend/app/repositories/cache/cache_invalidation_unit_of_work.py`
- **Does:** `InvalidationList` is a notebook of planned cache changes (keys to delete, counters to increment). `CacheInvalidationUnitOfWork` wraps the real unit of work: `commit` commits the database first and only then applies the notebook; `rollback` rolls back and forgets the notebook.
- **Must not:** apply anything before the commit succeeded.

### Unit of Work
- **Files:** `backend/app/repositories/abstract_unit_of_work.py` (the contract), `backend/app/repositories/db/unit_of_work.py` (database)
- **Does:** one transaction per business operation: `commit` on success, `rollback` if an exception leaves the `with` block. `__enter__` and `__exit__` are written once in `AbstractUnitOfWork`; `commit` and `rollback` are implemented by the database unit of work and by the cache wrapper.
- **Must not:** know the business meaning of the operation.

### Assistant (LLM client)
`POST /api/agent/ask` goes through `AgentService`, which runs the loop of an agent: it asks the model (`LlmClientInterface.chat`, implemented by `NemotronClient` for the NVIDIA API), runs the tools the model asks for (`AgentTools`: `search_notes`, `get_note`, `list_notes`, `propose_note`; none of them writes) and goes on until the model answers with text or a limit is reached (4 steps, 20 s). Before the loop the app finds the pieces of the project documents that are close in meaning to the question (embeddings in PostgreSQL with pgvector). `search_notes` falls back to a search by words when the search by meaning is not available. The client raises its own errors (`LlmTimeoutError`, `LlmUnavailableError`), because without an answer there is nothing to return; the search is a help, so a failure of it does not stop the answer. Without a key `main.py` plugs in `UnconfiguredLlmClient`, so the app starts and the route answers `503`. Details: [agent.md](agent.md).

### Domain
- **Files:** `backend/app/domain/note.py`, `backend/app/domain/errors.py`
- **Does:** entities (`Note`) and domain errors (`NoteNotFoundError`, ...): the shared language of all layers.
- **Must not:** import FastAPI or psycopg.

### Config
- **Files:** `backend/app/config/settings.py` (`Settings`, reads `.env`), `backend/app/config/constants.py` (every constant of the application: limits such as text length, page sizes, batch size, question length; fixed names and formats such as the request id header, the log format, the safe headers; the model address, the migrations folder)
- **Does:** all settings in one place; the constants do not change per environment, so they are not settings. A module does not define its own constants: it imports them from here.
- **Must not:** be replaced by scattered `os.environ` calls.

### Infrastructure
- **Files:** `backend/app/repositories/db/migrate.py`, `db/migrations/*.sql`, `backend/app/observability/logging_config.py`, `Makefile`, `.github/workflows/`, `backend/Dockerfile`, `docker-compose.yml`, `docker-compose.override.yml`, `nginx/default.conf`
- **Does:** database schema (versioned SQL migrations, table `schema_migrations`), running, checks, CI, the container image and the Docker stack (next section).

## Docker stack

```
Browser
  │  port 80
  ▼
nginx ──────────────► serves frontend/ (static files)
  │  /api/  http://app:8000
  ▼
app (FastAPI, Uvicorn) ──► db (PostgreSQL)
  │                          ▲
  └──► redis (cache)         │
migrate (one-shot) ──────────┘

app ──UDP 8125──► graphite ◄── grafana (127.0.0.1:3000)

app ──HTTP──► glitchtip ──► glitchtip-db     (only with the profile `errors`; UI on 127.0.0.1:8001)
```

| Service | Image | Job |
|---|---|---|
| `nginx` | `nginx:1.27` | the public entry: serves `frontend/`, forwards `/api/` to `app` with the client headers |
| `app` | `notes-app` (built from `backend/Dockerfile`) | the API; healthy when `GET /api/health` answers `200` |
| `migrate` | `notes-app` (the same image) | runs `python -m app.repositories.db.migrate` and exits; its command replaces the default `CMD` |
| `seed` | `notes-app` (the same image) | runs `python -m app.seed` and exits: with `SEED_NOTES_COUNT` above 0 it puts that many demo notes into an **empty** database (never into one that has notes), with creation times spread over 30 days; the texts come from `scripts/demo_notes*.py`, mounted as `/scripts`; `app` starts after it |
| `index-docs` | `notes-app` (the same image) | runs `python -m app.index_docs` and exits: embeds `README.md` and `docs/*.md` for the assistant's search (needs `NVIDIA_API_KEY`; without it, or when the model fails, it exits with 0); `app` starts after it |
| `db` | `pgvector/pgvector:pg16` | PostgreSQL 16 with the extension pgvector (embeddings and the search by meaning); the same data format as `postgres:16`; data in the volume `pgdata`; healthy when `pg_isready` succeeds |
| `redis` | `redis:8.12-alpine` | the cache: at most 64 MB, least recently used keys are evicted when full (`allkeys-lru`), no snapshots on disk; healthy when `redis-cli ping` answers |
| `graphite` | `graphiteapp/graphite-statsd:1.1.10-5` | StatsD and Graphite; retention and percentiles set by files in `graphite/`; data in `graphite_data` |
| `grafana` | `grafana/grafana:11.4.0` | data source and dashboard provisioned from `grafana/`; published on `127.0.0.1:3000` |
| `glitchtip` | `glitchtip/glitchtip:6` | only with the profile `errors`: the error tracker (web, worker and migrations in one container); UI on `127.0.0.1:8001` |
| `glitchtip-db` | `postgres:16` | only with the profile `errors`: the database of the tracker (volume `glitchtip_db_data`), separate from the notes database |
| `simulator` | `python:3.14-slim` | only with the profile `demo`: runs `scripts/simulate_users.py` against `http://nginx` after `app` is healthy; CI does not start it |

**Start order** (`depends_on` with conditions): `db` healthy → `migrate` completed successfully → `app` healthy → `nginx`. A failed migration stops the chain, so the app never runs on an old schema. `app` does **not** wait for `redis` or `graphite` on purpose: the cache and the metrics are optional and the app must work without them.

**Networks:** `frontend` (nginx, app), `backend` (app, migrate, db, redis), `metrics` (app, graphite, grafana), `monitoring` (grafana only, because an internal network cannot publish a port), `tracking` (app, glitchtip, glitchtip-db) and `tracker_ui` (glitchtip only, for the same reason). `backend`, `metrics` and `tracking` are `internal: true`. Nginx cannot reach the database, the monitoring services cannot reach the database or Redis, and the tracker cannot reach the notes database. `app` does not wait for the tracker.

**Memory:** every long-running service has a `mem_limit` and restarts `unless-stopped`; the measurement is in the README.

**Configuration:** one `.env` serves two worlds. Database user, password and name come from it. The host differs (`localhost` for `make run`, `db` inside Compose), so Compose sets `POSTGRES_HOST=db` itself.

**Local development:** `docker-compose.override.yml` is merged automatically and publishes the database on `127.0.0.1:5432` (through an extra normal network, because an internal one cannot publish ports). CI and production use `docker compose -f docker-compose.yml`, which ignores it.

**Image:** pinned `python:3.14-slim`, dependencies installed before the code is copied (layer cache), non-root user, `CMD` in exec form so the process receives the stop signal. `.dockerignore` is an allowlist: only `backend/requirements.txt`, `backend/app` and `db/migrations` enter the image, never `.env`.

## Cache

Redis keeps copies of notes so repeated reads skip the database. The database stays the source of truth: the cache only makes reads faster and may be empty, stale for a short time, or down.

### Keys

| Key | What lies under it |
|---|---|
| `notes:v1:note:{id}` | one note as JSON |
| `notes:v1:page:gen={generation}:{limit}:{offset}` | one page of the list as JSON |
| `notes:v1:page_generation` | a counter: the current "generation" of all pages |

`v1` is the format version: bump it when the stored JSON changes, so old entries are never read as the new format. A missing counter counts as generation `0`.

### Read (cache-aside)

1. Ask the cache. A hit returns the stored note or page.
2. A miss (or a damaged entry, or a Redis failure) asks the database repository.
3. The answer is stored in the cache with a lifetime (`CACHE_TTL_SECONDS`) and returned.

A missing note (`None`) is **not** cached; an empty page **is** (it is a normal answer, and a write moves the generation, so it does not stay wrong).

### Write (invalidation after the commit)

```
service: with unit_of_work:
           repository.update_note(...)        → real SQL, plus a note in the InvalidationList
         (end of the block, no exception)
           commit the database                → the data is saved
           apply the InvalidationList         → delete the note key, increment page_generation
```

| Operation | Planned in the list |
|---|---|
| create | increment `page_generation` |
| update, delete (when something changed) | delete the key of the note, increment `page_generation` |
| batch delete | delete the keys of the really deleted notes, increment `page_generation` once |

Why after the commit: before it, other readers still see the old data, so a cleaned cache would be refilled with the old value. Why a counter for pages: the pages of a list have unknown keys (any `limit` and `offset`), so instead of deleting them all the app moves to a new generation and the old pages are never read again and expire by themselves. A note key is known exactly, so it is deleted directly. A rollback clears the list, so the cache stays as it was. Reads have no unit of work.

### Failures

| Situation | What happens |
|---|---|
| Redis down or slow | `RedisCache` logs a `WARNING` and answers as a miss or does nothing; the request goes on with the database. The client has short timeouts (`REDIS_TIMEOUT_SECONDS`, default `0.2`) and no retries |
| a damaged entry (not valid JSON, missing field) | treated as a miss: warning, read from the database, entry rewritten |
| the app is down between the commit and the cache cleaning | the entry stays stale until its lifetime ends (the safety net) |

### Settings

| Variable | Default | Meaning |
|---|---|---|
| `REDIS_HOST` | `localhost` (`redis` in Compose) | where Redis is |
| `REDIS_PORT` | `6379` | its port |
| `CACHE_TTL_SECONDS` | `60` | how long an entry lives |
| `REDIS_TIMEOUT_SECONDS` | `0.2` | timeout for connecting to and waiting for Redis |

### Assembly

`main.py` creates one Redis client at startup (it does not connect until used) and per request builds: `InvalidationList`, `CachedNotesRepository(DbNotesRepository, cache, ttl, list, metrics)`, `CacheInvalidationUnitOfWork(DbUnitOfWork, cache, list)`, `NotesService`. The repository and the unit of work **must share the same list**; the component test for the service catches a wiring mistake here.

## Connection pool

Before the pool every request opened a new PostgreSQL connection and closed it at the end, also when the answer came from the cache. Opening a connection costs more than a cache hit, and `max_connections` of PostgreSQL limits the whole API. A pool keeps ready connections and lends them.

| Moment | What happens |
|---|---|
| import of `main.py` | the pool object is created with `open=False`: it connects to nothing (so imports and tests need no database) |
| startup (`lifespan`, before `yield`) | `pool.open()` opens `MIN_SIZE` connections in the background, then the notes counter thread starts and borrows a connection from the pool |
| a request | `provide_notes_service` calls `pool.getconn()`, builds the layers on the connection, `yield`s the service |
| the end of a request (`finally`) | `connection.rollback()`, then `pool.putconn(connection)` |
| shutdown (`lifespan`, after `yield`) | the notes counter is stopped and awaited first (it uses the pool), then `pool.close()` |

**No free connection.** `getconn()` waits `POSTGRES_POOL_TIMEOUT_SECONDS`, then raises `PoolTimeout`. `provide_notes_service` catches it and looks at the pool statistics: when `pool_size` has reached `max_size`, all connections are open and in use, and it raises `DatabaseBusyError` (overload, a `WARNING`); when the pool holds fewer connections, it cannot open new ones and the database does not answer, so it raises `DatabaseUnreachableError` (an outage, an `ERROR`). Both are raised `from error`, so the cause is kept, and both are a `503`. Two exception types are two cards in the tracker. The handlers never import the pool library.

**Decisions**

| Decision | Why |
|---|---|
| `getconn()` stands outside the `try/finally` | if it fails, there is no connection to give back; inside the `try` the `finally` would raise `UnboundLocalError` and hide the real error |
| `rollback()` before `putconn()` | after `putconn` the connection belongs to the pool and another request may take it; a late rollback would cancel a stranger's transaction. A unit test checks the order |
| `getconn`/`putconn` and an explicit `rollback()` instead of `with pool.connection()` | the `with` form commits at the end when no error happened; here only the unit of work commits, so the cache is cleaned exactly after the commit |
| `open=False` plus `open()` in the `lifespan` | no connections at import; the pool lives exactly as long as the app |
| the health check does not use the pool | it must answer even when the pool is exhausted |
| `MAX_SIZE` default 10 | the usual start (5-20 per instance); the sum over all instances must stay below `max_connections` |

Settings: `POSTGRES_POOL_MIN_SIZE` (2), `POSTGRES_POOL_MAX_SIZE` (10), `POSTGRES_POOL_TIMEOUT_SECONDS` (2.0). In Docker they are passed to the `app` service in `docker-compose.yml` (`${NAME:-default}`): Compose reads `.env` only for substitution, a variable that is not listed under `environment` never reaches the container.

Extra connections are closed by the pool only after they stay idle for `max_idle` (10 minutes by default), so after a load peak the number of open connections stays high for a while.

## Layer rules

```
handlers, middleware  ──▶  services  ──▶  repositories (+ cache)  ──▶  domain
                              └────────▶  clients (the model)
```

A layer imports only from the layers below it (and from `config`, `domain` and `observability`: logging, error tracker, metrics). Handlers never import repositories, services never import handlers, the domain imports nothing. `backend/tests/unit/test_layers.py` reads the imports of every file and fails on a wrong direction; the same test file checks the checker on small examples.

Between two layers goes an object: the handler builds a request object of the service from the API schema and turns the entity it gets back into an API schema (`handlers/mappers.py`). The service does not know the API schema, so a change of the API does not reach it.

## Where each decision lives

| Decision | Layer |
|---|---|
| Shape and limits of input data | Schema |
| "Note does not exist is an error" | Service |
| Which ids were really deleted | DB repository (fact) |
| "Not all ids deleted, so roll back everything" | Service (raises inside `with`) |
| Commit / rollback | Unit of Work |
| Read through the cache, what to store | Cached repository |
| Which cache entries a write makes stale | Cached repository (plans in the `InvalidationList`) |
| When the planned changes run (only after a successful commit) | Cache unit of work |
| A Redis failure must not break a request | `RedisCache` |
| 404 / 400 / 422 / 500 | Error mapping |
| SQL text | DB repository |
| "Can the app reach the database?" | DB check (`repositories/db/health.py`) |
| `200` or `503` for the health route | Health handler |
| Which real function fills which empty provider | `main.py` |
| How many connections the app may open, how long a request waits | Pool settings (`config/settings.py`), pool in `main.py` |
| No free connection is a `503`, not a hang; busy or unreachable | `DatabaseBusyError` / `DatabaseUnreachableError` raised in `provide_notes_service`, mapped in Error mapping |
| Which errors become a card in the tracker | Error mapping (an explicit `capture_exception` in three handlers; 4xx none) |
| What must never leave the app in a report | `observability/sentry_setup.py` (options and the `before_send` filter) |
| Who starts first, who waits | Compose `depends_on` conditions |
| Who can reach the database | Compose networks |
| What is counted as a request, under which name | Metrics middleware |
| When a note counts as created, updated or deleted | Service (after the commit) |
| A metrics failure must not break a request | `StatsdMetrics` |
| Which provider answers questions, library errors become our errors | `NemotronClient` behind `LlmClientInterface` (`chat(messages, tools)`) |
| A model failure is `503`, a slow model is `504`, the question never goes to the log | Error mapping (`handle_llm_unavailable`, `handle_llm_timeout`) |
| What is visible from outside | Compose `ports` (nginx; Grafana on the local address) |

## Error flow

```
DbNotesRepository   returns None / list of ids      (facts)
Service             raises NoteNotFoundError        (decision)
Error mapping       turns it into HTTP 404          (translation)
```

Each level speaks its own language: SQL results, domain errors, HTTP statuses.

## Transaction flow (batch delete)

1. Service normalizes ids: `sorted(set(note_ids))`.
2. Inside `with unit_of_work`, repository runs one `UPDATE ... WHERE id = ANY(%s) ... RETURNING id`.
3. Service compares requested ids with returned ids (set difference).
4. If something is missing, service raises `NoteNotFoundError` inside the block, so the unit of work rolls back (all or nothing).
5. Otherwise the block ends, `commit` runs, then the service logs the event.

## Testing by layer

| Layer | How it is tested |
|---|---|
| Service | unit tests with `FakeNotesRepository` and `FakeUnitOfWork` (no database) |
| Handler | `TestClient` with a service built on fakes |
| Logging, middleware | `caplog`, `TestClient` |
| Health route | `TestClient` with the database check replaced by a fake function |
| Database check | `monkeypatch` replaces `psycopg.connect` with a fake connection; `caplog` checks the `WARNING` |
| Docker stack | not unit tests: CI starts it with Docker Compose and calls the API with `curl` from outside |
| Migration runner | `tmp_path` + `monkeypatch` |
| Redis cache | `RedisCache` on a fake client that holds data or fails on demand; `caplog` checks the `WARNING` |
| Taking and giving back a pool connection | unit tests of `provide_notes_service` with a fake pool and a fake connection that write their calls into one list |
| `503` for a busy pool | `TestClient` with a service provider that raises `DatabaseBusyError` |
| Cached repository, invalidation list, cache unit of work | unit tests on `FakeNotesRepository` and `FakeRedisCache`; call counters show that the database was not asked |
| Service with the cache layers | component test: the chain assembled as in `main.py`, only service methods called |
| Assistant service, model client, `/api/agent/ask` | `FakeLlmClient`; the client on a fake library object; `TestClient` for statuses; no network |
| Metrics | a `FakeMetrics` that remembers calls; `StatsdMetrics` against a real local UDP socket |
| DB repository (SQL) | not covered yet (follow-up: tests against a real database) |

Tests are split by level into `backend/tests/unit/` and `backend/tests/component/`. The full list with what each test checks is in [docs/tests.md](tests.md).

## Not implemented yet

Authentication and authorization, mappers between entities and DTOs, background jobs (e.g. purge of soft-deleted notes), external gateways, messaging, rate limiting, alerts and tracing.

Known limits of the cache: a stopped Redis still costs a failed attempt and a `WARNING` per cache call (a circuit breaker would silence it); a request holds a pool connection even on a cache hit (a lazy connection would free it); ids that never exist are not cached, so repeated reads of them reach the database.

For the deployment side (image registry, HTTPS, secrets manager, several workers) see "Production notes" in the README.