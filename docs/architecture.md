# Architecture

Layered backend: **handler → service → repository interface → DB repository → PostgreSQL**.
Each layer knows only about the layer below it, never the other way round.

```
Client
  │  HTTP
  ▼
Handler (FastAPI routes, schemas, error mapping, middleware)
  │  calls
  ▼
Service (business rules, transaction boundary)
  │  depends on the interface, not on Postgres
  ▼
NotesRepository (abstract interface)
  ▲  implemented by
  │
DbNotesRepository (SQL, psycopg)  ──►  PostgreSQL
```

Service depends on the **interface** (Dependency Inversion), so tests can plug in
`FakeNotesRepository` and run without a database.

## Layers

### Handler (transport layer)
- **Files:** `backend/app/handlers/notes_handler.py`
- **Does:** receives the HTTP request, gets already validated data, calls the service, returns status code and body.
- **Must not:** contain business rules, SQL, or decide transaction boundaries.
- **Rule of thumb:** a route function is a few lines: call the service, return the result.

### Schemas (DTO = Data Transfer Object)
- **Files:** `backend/app/handlers/schemas.py`
- **Does:** describes the shape of data at the API border: types, `min_length`, `max_length`, `ge`/`le`.
- **Must not:** know anything about the database.

### Error mapping
- **Files:** `backend/app/handlers/errors.py`
- **Does:** translates domain errors into HTTP responses (`NoteNotFoundError` → 404, empty/too long text → 400, validation → 422, unexpected → 500), keeps one response format `{"detail": ...}`, logs client errors as WARNING and unexpected errors as ERROR with a traceback.
- **Must not:** invent new business rules.

### Middleware
- **Files:** request id middleware in `backend/app/`
- **Does:** cross-cutting work for every request: creates `request_id` (stored in a `ContextVar`), logs the request, returns the id to the client.
- **Must not:** know about specific endpoints.

### Health check
- **Files:** route `backend/app/handlers/health.py`, check `backend/app/repositories/db/health.py`
- **Does:** `GET /api/health` answers whether the app can reach the database. The check opens its own connection (2 seconds timeout) and runs `SELECT 1`; it returns `True` / `False` and writes a `WARNING` on failure. The route turns `True` into `200` and `False` into `503` with `{"detail": ...}`.
- **Runs only when called:** nothing watches the database in the background. In the Docker stack the container healthcheck calls it every 10 seconds.
- **Must not:** send the reason of a failure to the client (it goes to the log only).

### Application assembly (`main.py`)
- **Files:** `backend/app/main.py`
- **Does:** the only place that knows all parts. It creates `Settings` and the app, registers error handlers and middleware, replaces the empty providers of the handlers with real ones (`get_notes_service` → `provide_notes_service`, `healthcheck_database` → `provide_database_healthcheck`) through `dependency_overrides`, and includes the routers.
- **Must not:** contain business rules. Tests build their own small app and replace the same providers with fakes.

### Service (business layer)
- **Files:** `backend/app/services/notes_service.py`
- **Does:**
  - business rules (text is not empty, note must exist, batch size, duplicates);
  - raises domain errors (`NoteNotFoundError`, validation errors);
  - owns the **transaction boundary** with `with self._unit_of_work:`;
  - logs business events (`Note created id=...`) without user data.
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

### Unit of Work
- **Does:** one transaction per business operation: `commit` on success, `rollback` if an exception leaves the `with` block.
- **Must not:** know the business meaning of the operation.

### Domain
- **Does:** entities (`Note`) and domain errors (`NoteNotFoundError`, ...): the shared language of all layers.
- **Must not:** import FastAPI or psycopg.

### Config
- **Files:** `Settings` (reads `.env`)
- **Does:** all settings in one place.
- **Must not:** be replaced by scattered `os.environ` calls.

### Infrastructure
- **Files:** `backend/app/migrate.py`, `db/migrations/*.sql`, logging config, `Makefile`, `.github/workflows/`, `backend/Dockerfile`, `docker-compose.yml`, `docker-compose.override.yml`, `nginx/default.conf`
- **Does:** database schema (versioned SQL migrations, table `schema_migrations`), running, checks, CI, the container image and the Docker stack (next section).

## Docker stack

```
Browser
  │  port 80 (the only published port)
  ▼
nginx ──────────────► serves frontend/ (static files)
  │  /api/  http://app:8000
  ▼
app (FastAPI, Uvicorn) ──► db (PostgreSQL)
                             ▲
migrate (one-shot) ──────────┘
```

| Service | Image | Job |
|---|---|---|
| `nginx` | `nginx:1.27` | the only entry from outside: serves `frontend/`, forwards `/api/` to `app` with the client headers |
| `app` | `notes-app` (built from `backend/Dockerfile`) | the API; healthy when `GET /api/health` answers `200` |
| `migrate` | `notes-app` (the same image) | runs `python -m app.migrate` and exits; its command replaces the default `CMD` |
| `db` | `postgres:16` | data in the volume `pgdata`; healthy when `pg_isready` succeeds |

**Start order** (`depends_on` with conditions): `db` healthy → `migrate` completed successfully → `app` healthy → `nginx`. A failed migration stops the chain, so the app never runs on an old schema.

**Networks:** `frontend` (nginx, app) and `backend` (app, migrate, db). `backend` is `internal: true`, so nothing outside can reach it, and nginx cannot reach the database. `app` sits in both and is the only bridge.

**Configuration:** one `.env` serves two worlds. Database user, password and name come from it. The host differs (`localhost` for `make run`, `db` inside Compose), so Compose sets `POSTGRES_HOST=db` itself.

**Local development:** `docker-compose.override.yml` is merged automatically and publishes the database on `127.0.0.1:5432` (through an extra normal network, because an internal one cannot publish ports). CI and production use `docker compose -f docker-compose.yml`, which ignores it.

**Image:** pinned `python:3.14-slim`, dependencies installed before the code is copied (layer cache), non-root user, `CMD` in exec form so the process receives the stop signal. `.dockerignore` is an allowlist: only `backend/requirements.txt`, `backend/app` and `db/migrations` enter the image, never `.env`.

## Where each decision lives

| Decision | Layer |
|---|---|
| Shape and limits of input data | Schema |
| "Note does not exist is an error" | Service |
| Which ids were really deleted | DB repository (fact) |
| "Not all ids deleted, so roll back everything" | Service (raises inside `with`) |
| Commit / rollback | Unit of Work |
| 404 / 400 / 422 / 500 | Error mapping |
| SQL text | DB repository |
| "Can the app reach the database?" | DB check (`repositories/db/health.py`) |
| `200` or `503` for the health route | Health handler |
| Which real function fills which empty provider | `main.py` |
| Who starts first, who waits | Compose `depends_on` conditions |
| Who can reach the database | Compose networks |
| What is visible from outside | Compose `ports` (only nginx) |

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
| DB repository (SQL) | not covered yet (follow-up: tests against a real database) |

## Not implemented yet

Authentication and authorization, mappers between entities and DTOs, cache, background jobs (e.g. purge of soft-deleted notes), external gateways, messaging, rate limiting, metrics and tracing, connection pool.

For the deployment side (image registry, HTTPS, secrets manager, several workers) see "Production notes" in the README.