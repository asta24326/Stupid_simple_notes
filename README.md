# Stupid Simple Notes

A notes service with an **AI agent** inside, built from scratch as a learning project in backend, DevOps and applied AI, and run like a small production system: a layered **FastAPI** backend on **PostgreSQL** (with **pgvector**) and **Redis**, a **RAG** search by meaning, an **agent** that uses tools in a loop with limits, metrics and error tracking, HTTPS on AWS, and a built-in demo for reviewers. The whole stack starts with one Docker Compose command.

- Live demo: https://stupidsimplenotes.duckdns.org (press **Start demo**, then **Dashboard**)
- Source: https://github.com/asta24326/Stupid_simple_notes

## Highlights

| Area | What is built | Details |
|---|---|---|
| **AI agent** | The assistant is a model that asks for tools and our code runs them, in a loop with limits (4 steps, 20 s, size of a result). Tools: `search_notes`, `get_note`, `list_notes`, `propose_note`. **No tool writes**: a note is saved only when the user presses a button, so an order hidden in a note cannot delete anything | [agent.md](docs/agent.md) |
| **RAG** | Embeddings in PostgreSQL with pgvector. The project documents (README, `docs/`) are cut into pieces and embedded by a one-shot job; notes are embedded by a background job, so saving a note never waits for a model. The assistant answers questions about the project from the pieces it finds | [agent.md](docs/agent.md) |
| **Graceful degradation** | The search is a help, not a requirement. The embedding model down: the documents are skipped and `search_notes` falls back to a search by words in PostgreSQL. Redis down: reads go to the database. A tool fails: the model gets an error to react to. Every step has a metric | [agent.md](docs/agent.md), [metrics.md](docs/metrics.md) |
| **Prompt and model safety** | Notes and tool results are marked as data, not instructions; unknown tools and bad arguments are reported back to the model; a question never reaches the log; limits per visitor in Nginx | [agent.md](docs/agent.md) |
| **Architecture** | Handlers, services, repositories, domain; request objects between the layers; interfaces for the cache, metrics, model and embedding clients, so everything is tested with fakes; a test checks the direction of imports | [architecture.md](docs/architecture.md) |
| **Observability** | StatsD, Graphite, Grafana dashboard (requests, latency percentiles, cache, errors, and for the assistant: questions, answer time, tool calls, steps, fallbacks, problems), error tracking with GlitchTip | [metrics.md](docs/metrics.md) |
| **Deploy** | Docker Compose on AWS EC2, automatic HTTPS (Caddy, Let's Encrypt), Nginx with limits, Security Groups, a budget alert; the deploy branch is `production` | [deploy.md](docs/deploy.md) |
| **Demo for reviewers** | The button **Start demo** runs imitated users and errors on purpose for two minutes, with a read-only Grafana; a **seeder** fills an empty database with 140 realistic notes at the first start, so a reviewer sees the system working without any setup | [demo.md](docs/demo.md), [deploy.md](docs/deploy.md) |
| **Quality** | 334 unit and component tests without a network, CI on GitHub Actions (start of the whole stack, API tests), formatting and lint checks before a commit | [tests.md](docs/tests.md) |

## Architecture

![High-level architecture of the Notes API](docs/High_level_architecture_diagram.png)

The assistant is an agent: the model asks for read-only tools (`search_notes`, `get_note`, `list_notes`), our code runs them, and the result goes back to the model in a loop with limits (steps, time, size). The pieces of the project documents are found by meaning (RAG, embeddings in PostgreSQL with pgvector) before the loop. The model can also offer a new note with `propose_note`, but nothing is written by a tool: the note is created only when the user presses the button in the browser. Details: [docs/agent.md](docs/agent.md).

See [docs/architecture.md](docs/architecture.md) for the detailed description and the architectural decisions.

```
Client ──▶ Nginx ──▶ FastAPI app ──▶ handler ──▶ NotesService ──▶ repository ──▶ cache ──▶ Redis
                          │                                                └─────────▶ PostgreSQL (on a miss)
                          │
                          ├── handler ──▶ AgentService ──▶ LLM client ──HTTPS──▶ NVIDIA API (the model)
                          │                    └── tools (read-only) ──▶ notes, search by meaning (pgvector)
                          │
                          └── middleware: request id, one log line per request, request metrics
```

| Layer            | Role                                                                                                                                               |
| ---------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| `handlers`     | HTTP only: routes, status codes, mapping domain errors to responses; turns a request into a request object of the service and the result into a response schema |
| `middleware`   | work for every request: request id, one log line, request metrics (`backend/app/middleware/`)                                                      |
| `services`     | business rules: text validation, log events (`NotesService`); the assistant (`AgentService`). Takes one request object per operation (`services/models.py`). Knows nothing about HTTP or SQL |
| `repositories` | storage behind an interface; the real one talks to PostgreSQL, and a cached one in front of it reads through Redis                                 |
| `clients`      | external services behind an interface: the model client (`LlmClientInterface`, `NemotronClient`) turns the errors of the library into our own (`backend/app/clients/llm/`) |
| `cache`        | the cache contract, the Redis implementation and the list of cache changes planned by a write (`backend/app/repositories/cache/`)                |
| `unit of work` | transaction boundary (interface in `repositories/abstract_unit_of_work.py`, database implementation in `repositories/db/unit_of_work.py`): commit on success, rollback on error; a wrapper cleans the cache only after the commit |
| `domain`       | the entity all layers share (`Note`) and the errors of the application (`domain/errors.py`); imports nothing                                       |
| `observability`| logging setup, error tracker setup, request id storage and the metrics client (`backend/app/observability/`)                                        |
| `config`       | settings from environment variables (`settings.py`) and every constant of the application (`constants.py`)                                         |

Each layer depends on the next one only through an interface, so the tests replace the database with in-memory fakes. The direction of imports is `handlers → services → repositories → domain`: a lower layer never imports a higher one, and `backend/tests/unit/test_layers.py` fails if it does.

Between the layers goes an object, not loose values: a handler builds a request object of the service (`CreateNoteCommand`, `GetNoteQuery`, ...; a command changes data, a query reads) and turns the result into an API schema (`handlers/mappers.py`), so the API can change its shape without touching the service.

```
backend/            the application (FastAPI), its tests, Dockerfile, requirements
frontend/           browser interface: plain HTML, CSS and JS, served by Nginx
nginx/              reverse proxy and static files
db/migrations/      numbered .sql migrations
grafana/            dashboard and data source (provisioning)
graphite/           metrics storage settings
scripts/            check and fix scripts, the traffic simulator for the demo
docs/               architecture, agent, metrics, tests, error tracking, demo
docker-compose.yml  the whole stack
```

```
backend/
  app/
    handlers/          routes (notes, assistant, health), API schemas, mappers, error handlers
    middleware/        request id, request metrics
    services/          NotesService, AgentService and their request objects (models.py)
    clients/llm/       model client interface, NemotronClient, a stand-in for "no key"
    repositories/      repository interface, PostgreSQL implementation, the cached repository
      cache/           cache contract, Redis cache, list of planned changes, cache unit of work
    observability/     logging setup, error tracker setup, request id, and metrics/ (contract and the StatsD client)
    domain/            Note (the entity all layers share) and errors.py (empty text, text too long, note not found, ...)
    config/            settings.py (environment variables) and constants.py (all constants: limits, formats, names)
    main.py            application assembly
  tests/
    unit/              one class at a time, dependencies replaced by fakes; test_layers.py checks the direction of imports
    component/         several layers together on fakes (handlers, service with the cache)
```

## Features

- List notes, newest first, with pagination (`limit`, `offset`)
- Read, create, update and delete a note
- Text rules: not empty, at most 10000 characters
- One error format for every failure
- Request id on every request (`X-Request-Id`), visible in the response and in every log line
- Logging to stdout, level set by an environment variable
- Health check `GET /api/health`: `200` when the database answers, `503` when it does not
- Redis cache for reads, cleaned after the commit; the app keeps working when Redis is down
- PostgreSQL connection pool with a size limit; when no connection is free in time the API answers `503` instead of hanging
- Request, note and cache metrics (StatsD, Graphite) and the number of notes, with a ready Grafana dashboard; the API keeps working without them
- Unexpected errors (a `500`, a busy or an unreachable database) go to an error tracker (GlitchTip, Sentry protocol): one card per problem with a traceback, a counter and the request id, never with the text of a note; the API works the same without the tracker
- A demo mode: imitated users for the dashboard and `make` commands that break one service at a time (see [docs/demo.md](docs/demo.md))
- The whole stack (Nginx, FastAPI, PostgreSQL, Redis, migrations, Graphite, Grafana) starts with one Docker Compose command, locally or on one AWS server ([docs/deploy.md](docs/deploy.md))
- 334 unit and component tests for the service, the cache, the HTTP layer, the middleware, the assistant, the health check and the logging setup, plus a test that checks the direction of imports between the layers (see [docs/tests.md](docs/tests.md))
- A notes assistant that is an **agent** (see [docs/agent.md](docs/agent.md)): `POST /api/agent/ask` finds the pieces of the project documents that are close in meaning to the question (RAG: embeddings in PostgreSQL with pgvector), then runs a loop in which the model (NVIDIA Nemotron, free trial endpoint, behind a swappable client) asks for read-only tools (`search_notes`, `get_note`, `list_notes`) or offers a new note (`propose_note`, saved only by a click of the user); limits of steps, time and size stop the loop; a failed search falls back (to a search by words for the notes, to an answer without the documents); timeouts and provider failures become `504` and `503`; the question never reaches the log
- A **seeder** for a new machine: with `SEED_NOTES_COUNT=140` in `.env` (or `make seed`) a one-shot job puts 140 realistic notes into an empty database before the app starts (never into a database that already has notes), so the list, the pagination and the assistant have something to show; see [docs/deploy.md](docs/deploy.md)
- A demo for reviewers (laptop and server): the button **Start demo** runs a few imitated users for two minutes (limited: one run at a time, a pause, a limit per day), the link **Dashboard** opens Grafana (on the server for viewing only), and a few errors are raised on purpose through our real error handlers; see [docs/deploy.md](docs/deploy.md)
- A small browser interface (plain HTML, CSS and JS, served by Nginx) to show that everything works: two windows side by side, notes (list with "Load more", create, edit, delete) and the assistant chat

![The browser interface: the notes window and the assistant chat](docs/UI_design.png)

## Run the whole stack in Docker

Requirements: Docker with Docker Compose.

```bash
cp .env.example .env   # then set your own passwords
docker compose up -d --build --wait
```

**Demo notes on a new machine (the seeder).** An empty database has nothing to show. Put `SEED_NOTES_COUNT=140` into `.env` (or run `make seed`), and the one-shot job `seed` fills the **empty** database with 140 realistic notes (dates spread over 30 days; enough for the button "Load more") before the app starts. A database that already has notes is never touched, so the setting can stay on: a second start adds nothing. The notes then get their embeddings from the background job, and the assistant can find them. Without the setting the job does nothing.

The app is at http://localhost (Nginx, port 80), Grafana at http://127.0.0.1:3000 (user `admin`). Stop it with `docker compose down`; add `-v` only if you also want to delete the database data.

```
Browser ──▶ nginx :80 ──▶ app :8000 ──▶ db :5432
                            │            ▲
                            └─▶ redis    │
                             migrate ────┘  (runs once, then exits)

                          app ──UDP──▶ graphite ◀── grafana :3000
```

| Service                         | Role                                                                                                                 |
| ------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| `nginx`                       | the public entry (port 80): serves `frontend/` and forwards `/api/` to `app`                                   |
| `app`                         | FastAPI under Uvicorn; healthy when `GET /api/health` answers `200`                                              |
| `migrate`                     | one-shot job from the same image: `python -m app.repositories.db.migrate`, then it exits                                           |
| `db`                          | PostgreSQL 16, data in the volume `pgdata`                                                                         |
| `redis`                       | the cache: 64 MB at most, the least recently used keys are evicted, no data on disk                                  |
| `graphite`                    | StatsD and Graphite: receives and stores the metrics, data in the volume `graphite_data`                           |
| `grafana`                     | dashboards, published only on `127.0.0.1:3000`                                                                     |
| `glitchtip`, `glitchtip-db` | only with the profile `errors` (`make errors`): the error tracker and its own database; UI on `127.0.0.1:8001` |
| `simulator`                   | only with the profile `demo` (`make demo`): imitated users that create, read, change and delete their own notes  |

**Start order:** `db` healthy → `migrate` completed successfully → `app` healthy → `nginx`. If a migration fails, `app` and `nginx` do not start; the reason is in `docker compose logs migrate`. `app` does not wait for `redis` or `graphite`: the cache and the metrics are optional.

**Networks:** `frontend` (nginx, app), `backend` (app, migrate, db, redis), `metrics` (app, graphite, grafana), `monitoring` (grafana, so its port can be published), `tracking` (app, glitchtip, glitchtip-db) and `tracker_ui` (glitchtip, for the same reason). `backend`, `metrics` and `tracking` are `internal`: nothing outside can reach them. Nginx cannot reach the database, Graphite and Grafana cannot reach the database or Redis, and the tracker cannot reach the notes database. Only Nginx (80), Grafana (`127.0.0.1:3000`) and, with the profile `errors`, the tracker (`127.0.0.1:8001`) publish ports.

**Settings:** database user, password and name and `GRAFANA_ADMIN_PASSWORD` come from `.env` (Compose refuses to start without the Grafana password). Grafana stores that password when it creates its volume, so a later change of `.env` does not change it. `POSTGRES_HOST=db` is set by Compose and is not in `.env`: the same `.env` is used by `make run`, where the host is `localhost`.

## Run locally (development)

Requirements: Python 3.14, Docker with Docker Compose, `make`.

```bash
git clone https://github.com/asta24326/Stupid_simple_notes
cd Stupid_simple_notes
cp .env.example .env
make setup   # first time only: create backend/.venv, install packages, enable git hooks
make db      # start PostgreSQL in Docker
make migrate # create the tables
make run     # start the API with auto-reload
```

The API listens on http://localhost:8000. Interactive documentation (Swagger UI) is at http://localhost:8000/docs.

`make db` can reach PostgreSQL on `127.0.0.1:5432` because `docker-compose.override.yml` publishes that port; Compose reads this file automatically. CI and production run `docker compose -f docker-compose.yml`, which ignores it, so there the database has no published port.

All settings live in `.env`; `.env.example` lists every variable with a comment.

Other commands:

```bash
make test    # run the tests
make fix     # auto-format and fix lint errors
make check   # lint, format check and tests (run before every commit)
```

## Database migrations

The schema is versioned: every change is a numbered SQL file in `db/migrations/`, and one command applies the files that are not applied yet.

```bash
make db        # start PostgreSQL
make migrate   # apply new migrations
```

The runner (`backend/app/repositories/db/migrate.py`) remembers what it has applied in the table `schema_migrations`. A second run does nothing (`Nothing to apply`). Each migration runs in one transaction together with its record in that table, so a failed migration leaves the database unchanged and stops the run.

### Add a migration

1. Create the next file in `db/migrations/`: a four-digit number, an underscore and a short description, for example `0002_add_title_to_notes.sql`.
2. Write the SQL change in it, one topic per file.
3. Run `make migrate` and check the result.
4. Commit the file together with the code that needs it.

Rules:

- Never edit a migration that has been applied anywhere; fix mistakes with a new migration.
- There are no rollback files: changes only go forward.
- The baseline `0001_create_notes.sql` uses `IF NOT EXISTS`, so it also works on a database created before migrations existed.
- In the Docker stack the `migrate` service applies the migrations before `app` starts, and CI relies on it.

## Deleting notes

Notes are never removed from the table by the API. `DELETE` sets the column
`deleted_at` to the current time (**soft delete**), and every read query
filters `WHERE deleted_at IS NULL`, so a deleted note behaves like a missing
one: `404` on `GET`, `PUT` and a repeated `DELETE`.

**Why soft delete.** A mistaken delete can be fixed by hand in the database,
and the data stays available for audit. The cost is that rows pile up, so a
purge (physical removal of old rows) has to be done separately.

**Alternatives.**

| Approach                                                               | When it fits                                                         |
| ---------------------------------------------------------------------- | -------------------------------------------------------------------- |
| Hard delete (`DELETE FROM`)                                          | no need to recover, privacy requires real erasure                    |
| Soft delete (`deleted_at`)                                           | recovery or audit matters, tables are small or medium (this project) |
| Archiving (move old rows to an archive table or detach old partitions) | very large tables, old data is almost never read                     |

**Batch delete.** `POST /api/notes/batch-delete` with `{"ids": [1, 2, 3]}`
(1 to 100 ids) deletes all of them in one transaction: if any id does not
exist, the answer is `404` and nothing is deleted. `POST` is used because
`DELETE` with a body is not reliable through proxies.

## Cache

Reads of a note or a page of the list go to Redis first. On a miss the app reads PostgreSQL and stores the answer for `CACHE_TTL_SECONDS` (60 by default). The database stays the source of truth.

- **Keys:** `notes:v1:note:{id}` for a note, `notes:v1:page:gen={generation}:{limit}:{offset}` for a page. `v1` is the format version.
- **Writes** (create, update, delete, batch delete) change the database first. Only **after a successful commit** the app deletes the keys of the changed notes and moves the "generation" counter, which retires every cached page at once. A rollback leaves the cache as it was.
- **Not cached:** a note that does not exist. An empty page is cached.
- **Redis is optional:** when it is down or slow (timeout 0.2 s, no retries) the cache logs a `WARNING` and every request is answered from the database. A damaged entry in the cache is treated as a miss and rewritten.

| Variable                  | Default                              | Meaning                                         |
| ------------------------- | ------------------------------------ | ----------------------------------------------- |
| `REDIS_HOST`            | `localhost` (`redis` in Compose) | where Redis is                                  |
| `REDIS_PORT`            | `6379`                             | its port                                        |
| `CACHE_TTL_SECONDS`     | `60`                               | how long an entry lives                         |
| `REDIS_TIMEOUT_SECONDS` | `0.2`                              | timeout for connecting to and waiting for Redis |

The cache works in the Docker stack. `make run` starts only the API and no Redis is published to your computer, so locally it runs without the cache (and writes the warnings). To watch the cache in the stack: `docker compose exec redis redis-cli MONITOR`, then call the API.

How it is built, why a write cleans the cache after the commit, and why pages use a counter while notes use direct deletion: see [docs/architecture.md](docs/architecture.md#cache).

## Database connection pool

The app keeps a pool of PostgreSQL connections instead of opening a new one for every request. A request borrows a connection, uses it and gives it back; the connection stays open for the next request.

- **Start and stop:** the pool is created closed, opened at startup and closed at shutdown (FastAPI `lifespan`). It opens `POSTGRES_POOL_MIN_SIZE` connections in the background, so the app starts even when the database is down.
- **Under load** the pool grows up to `POSTGRES_POOL_MAX_SIZE` and never beyond it, so the app cannot take all connections of PostgreSQL (`max_connections`, 100 by default).
- **No free connection:** a request waits at most `POSTGRES_POOL_TIMEOUT_SECONDS`, then the answer is `503`. When all connections are open and in use, it is `{"detail": "Service is busy, try again later"}` (a `WARNING` in the log, a warning card in the tracker). When the pool cannot open connections, the database does not answer: `{"detail": "Service is temporarily unavailable, try again later"}` (an `ERROR` in the log, another card). The app keeps serving the other requests.
- **Giving back:** after every request (also after an error) the open transaction is rolled back and the connection returns to the pool. Writes are committed by the unit of work, never by the pool.
- The health check opens its own short connection and does not use the pool, so it still tells the truth when the pool is full.

| Variable                          | Default | Meaning                                        |
| --------------------------------- | ------- | ---------------------------------------------- |
| `POSTGRES_POOL_MIN_SIZE`        | `2`   | connections that stay open                     |
| `POSTGRES_POOL_MAX_SIZE`        | `10`  | the most connections the app opens             |
| `POSTGRES_POOL_TIMEOUT_SECONDS` | `2.0` | how long a request waits for a free connection |

Sizing: more connections are not faster. A common start is 5-20 per app instance; the sum over all instances must stay below `max_connections` of PostgreSQL (keep about 10 spare). `MIN_SIZE` must not be larger than `MAX_SIZE`, otherwise the app does not start.

Checked by hand with ApacheBench (`ab -t 10 -c 20 http://localhost/api/notes`) and `pg_stat_activity`: the app held exactly `MAX_SIZE` connections under load and nothing leaked afterwards. With `MAX_SIZE=1` and a tiny timeout most requests got `503` and the app stayed alive.

How it is built: see [docs/architecture.md](docs/architecture.md#connection-pool).

## Metrics

The app sends metrics to StatsD over UDP: requests, errors and duration per route template, created / updated / deleted notes, the total number of notes (a gauge, counted once an hour), and cache hits, misses and fallbacks. Graphite stores them, and the dashboard `Notes` in Grafana is provisioned from `grafana/dashboards/notes.json`, so it is there after the first start. A stopped metrics system does not stop the API: sending never waits, and network errors are logged at most once a minute.

| Variable                         | Default                                 | Meaning                                                                                                |
| -------------------------------- | --------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| `STATSD_HOST`                  | `localhost` (`graphite` in Compose) | where StatsD is                                                                                        |
| `STATSD_PORT`                  | `8125`                                | its UDP port                                                                                           |
| `NOTES_COUNT_INTERVAL_SECONDS` | `3600` (code), `10` (Compose)         | how often the number of notes is counted for the panel `Notes in total`; 10 s in Compose so the panel follows the demo, 3600 for a big table |
| `GRAFANA_ADMIN_PASSWORD`       | none, required by Compose               | password of the Grafana user `admin`                                                                 |

Metric names, concepts, decisions and limits: [docs/metrics.md](docs/metrics.md).

The service panels: requests, notes, cache, latency, errors.

![Grafana dashboard Notes: the service](docs/dashboards_examples/dashboard-service.png)

The assistant panels: answered and failed questions, answer time, the problems that "answered" does not show (a failed search, a fallback to the search by words, tool errors, answers cut by a limit), tool calls, steps per question and the background job that embeds the notes. The screenshot was taken while the embedding endpoint of the provider was down: the problems and the fallbacks are visible, and the questions were still answered.

![Grafana dashboard Notes: the assistant](docs/dashboards_examples/dashboard-assistant.png)

## Error tracking

Metrics say that 5xx grew; the error tracker says why. Unexpected errors go to GlitchTip (the Sentry protocol, so the normal `sentry-sdk` is used): one card per problem with a traceback, a counter, the environment, the release (the git hash) and the request id as a tag. Reported: a `500`, a busy database (a warning) and an unreachable database (a separate card). Not reported: `400`, `404`, `422` (the client's mistakes; they are in Grafana and in the log). The SDK sends in a background thread and does nothing without a DSN, so a missing or stopped tracker does not change the answers.

**Never the text of a note:** no request body, no cookies, no local variables, only a white list of headers; checked by tests and by a dump of the tracker database.

| Signal  | Question                                                        | Open it first when                        |
| ------- | --------------------------------------------------------------- | ----------------------------------------- |
| metrics | how many, how often, how slow? (Grafana, `127.0.0.1:3000`)    | someone says "it is slow" or "it is down" |
| errors  | which bug, where in the code, since which version? (`:8001`)  | the 5xx panel grew                        |
| logs    | what happened around one request? (`docker compose logs app`) | you have a card and want its surroundings |

`make errors` starts the stack with the tracker; the first start (register, create a project, copy the DSN) is in [docs/error-tracking.md](docs/error-tracking.md).

| Variable                  | Default                    | Meaning                                                              |
| ------------------------- | -------------------------- | -------------------------------------------------------------------- |
| `SENTRY_DSN`            | empty (SDK off)            | address of the tracker; in Compose `http://<key>@glitchtip:8000/1` |
| `SENTRY_ENVIRONMENT`    | `local`                  | the label `environment` of every event                             |
| `SENTRY_RELEASE`        | git hash (set by `make`) | the label `release`                                                |
| `GLITCHTIP_DB_PASSWORD` | none, required by Compose  | password of the tracker database                                     |
| `GLITCHTIP_SECRET_KEY`  | none, required by Compose  | secret key of GlitchTip                                              |

![Issues in GlitchTip after make chaos-db](docs/error-tracker-issues.png)

Concepts (SDK, DSN, grouping, release, privacy), the decisions and the limits: [docs/error-tracking.md](docs/error-tracking.md).

## Resources

Memory measured with `docker stats`, idle and under `ab -n 20000 -c 20 http://localhost/api/notes` (about 670 requests per second, no failures, p99 49 ms):

| Service      | Idle    | Under load | `mem_limit` |
| ------------ | ------- | ---------- | ------------- |
| `app`      | 62 MiB  | 67 MiB     | 256 MB        |
| `db`       | 22 MiB  | 33 MiB     | 512 MB        |
| `redis`    | 12 MiB  | 12 MiB     | 128 MB        |
| `nginx`    | 17 MiB  | 21 MiB     | 64 MB         |
| `graphite` | 237 MiB | 240 MiB    | 512 MB        |
| `grafana`  | 73 MiB  | 73 MiB     | 512 MB        |

Under this load `app` used 120-140 % CPU while its memory hardly changed: the processor is the first limit. The limits are starting values from a short test on a small database; on a real server they would be adjusted from memory graphs over weeks. A container above its limit is killed and restarted (`restart: unless-stopped`). Grafana first got 256 MB; with the dashboard open it sat at the limit (most of it file cache, the limit was reached over a thousand times, no kill) and was raised to 512 MB.

## Demo

`make demo` starts the stack with imitated users, so the dashboard has traffic. `make chaos-redis`, `make chaos-graphite`, `make chaos-db` and `make chaos-app` break one part at a time, `make restore` brings everything back, `make load` adds heavy read load, `make errors` adds the error tracker. After `make chaos-db` the tracker shows two cards: the lost connections (`500`) and the unreachable database (`503`). The story, the recorded answers and two Docker traps (a manual stop is never restarted) are in [docs/demo.md](docs/demo.md).

## API

Base URL: `http://localhost/api` in the Docker stack (through Nginx), or `http://localhost:8000/api` with `make run`. Requests and responses use JSON.

| Method     | Path                        | Success | Description                                                                    |
| ---------- | --------------------------- | ------- | ------------------------------------------------------------------------------ |
| `GET`    | `/api/health`             | `200` | health check: the app is up and the database answers (`503` otherwise)       |
| `GET`    | `/api/notes`              | `200` | list notes, newest first                                                       |
| `GET`    | `/api/notes/{id}`         | `200` | one note                                                                       |
| `POST`   | `/api/notes`              | `201` | create a note                                                                  |
| `PUT`    | `/api/notes/{id}`         | `200` | replace the text of a note                                                     |
| `DELETE` | `/api/notes/{id}`         | `204` | soft delete a note, no response body                                           |
| `POST`   | `/api/notes/batch-delete` | `204` | soft delete up to 100 notes in one transaction (all or none), no response body |

A note looks like this:

```json
{"id": 1, "text": "Buy milk", "created_at": "2026-11-26T19:40:01.123456"}
```

### `GET /api/notes`

Query parameters:

| Parameter  | Rules                 | Default |
| ---------- | --------------------- | ------- |
| `limit`  | integer from 1 to 100 | 50      |
| `offset` | integer, 0 or more    | 0       |

```bash
curl "http://localhost:8000/api/notes?limit=2&offset=1"
```

### `POST /api/notes` and `PUT /api/notes/{id}`

Body: `{"text": "..."}`, a non-empty string of at most 10000 characters.

```bash
curl -X POST -H "Content-Type: application/json" \
  -d '{"text":"Buy milk"}' http://localhost:8000/api/notes
```

### `GET /api/health`

Opens a connection to the database (it waits at most 2 seconds) and runs `SELECT 1`.

```bash
curl -i http://localhost/api/health
```

- database answers: `200` and `{"status": "ok"}`
- database does not answer: `503` and `{"detail": "Database is unavailable"}`; the reason goes to the log as a `WARNING`, never to the client

The check runs only when someone calls it. In the Docker stack the container healthcheck calls it every 10 seconds, so a stopped database shows up in the log and as `unhealthy` within one interval.

### `POST /api/agent/ask`

Body: `{"question": "..."}` (1 to 500 characters, spaces around are cut). Answer `200`: `{"answer": "..."}`. A bad question is `422`, a model that cannot answer is `503`, no answer in 20 s is `504`. Without `NVIDIA_API_KEY` the app starts and this route answers `503`. Details: [docs/agent.md](docs/agent.md).

### Errors

Every error has the same format:

```json
{"detail": "message"}
```

| Status                        | When                                                                                                                                                                                                                                                  |
| ----------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `400 Bad Request`           | text is empty or longer than 10000 characters                                                                                                                                                                                                         |
| `404 Not Found`             | no note with this id                                                                                                                                                                                                                                  |
| `422 Unprocessable Entity`  | wrong type (for example a number instead of a string) or `limit`/`offset` out of range; FastAPI checks this before our code runs. The response is always `{"detail": "Invalid request data"}`; which field was wrong is only written to the log |
| `500 Internal Server Error` | unexpected error; the response has no details, they are only written to the log                                                                                                                                                                       |
| `503 Service Unavailable`   | `GET /api/health`: the database does not answer; `POST /api/agent/ask`: the model cannot answer or no key is set; any other route: no free database connection in time (`{"detail": "Service is busy, try again later"}`)                                                                                          |

## Logging

Logs go to **stdout**, the place where Docker and hosting platforms collect them. One line looks like this:

```
2026-11-26 19:40:01,123 INFO [request_id:ab12cd34] app.handlers.middleware: POST /api/notes -> 201 (3.2 ms)
```

### Request id

Every request gets an id that appears in the response header `X-Request-Id` and in every log line written while the request is handled.

- If the client sends `X-Request-Id` and it matches `[A-Za-z0-9_-]{1,64}`, the service keeps it.
- Otherwise it generates a new 8-character id. Anything else (spaces, line breaks, non-ASCII characters, more than 64 characters) is rejected, so a client cannot forge log lines.
  To see everything that happened during one request:

```bash
curl -i -H "X-Request-Id: demo-1" http://localhost:8000/api/notes
make run | grep demo-1
```

### Levels

| Level       | What is written                                                                                                                                |
| ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| `INFO`    | one line per request (method, path, status, duration) and business events: `Note created id=1`, `Note updated id=1`, `Note deleted id=1` |
| `WARNING` | mistakes of the client: rejected text (400), note not found (404), invalid request data (422: field and error type, never the value)           |
| `ERROR`   | unexpected exception, written once, with the traceback                                                                                         |

Note text and other user data are never written to the log.

### Configuration

| Variable      | Values                                                    | Default  |
| ------------- | --------------------------------------------------------- | -------- |
| `LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` | `INFO` |

Setup lives in `backend/app/observability/logging_config.py`. It is called once at startup and is safe to call again: it replaces the handlers instead of adding new ones.

## Tests

```bash
make test    # all tests
make check   # lint, format check and tests
```

The tests do not need a database or Redis. They are split by level:

| Level      | Folder                       | What is real                                                             | What is replaced                       |
| ---------- | ---------------------------- | ------------------------------------------------------------------------ | -------------------------------------- |
| Unit       | `backend/tests/unit/`      | one class                                                                | everything it depends on (fakes)       |
| Component  | `backend/tests/component/` | several layers together (handlers, or the service with the cache layers) | PostgreSQL and Redis (in-memory fakes) |
| End-to-end | CI                           | the whole Docker stack                                                   | nothing                                |

Run one level from `backend/`: `python -m pytest tests/unit` or `python -m pytest tests/component`.

They cover:

- the service rules, commits and rollbacks of the unit of work
- every HTTP status of the API
- request id handling in the middleware, including unsafe header values
- logging: one `ERROR` with traceback for an unexpected failure, `WARNING` (not `ERROR`) for client mistakes, no note text in the log, request id filter, repeated logging setup
- the health check: `200` and `503` in the endpoint, and `True` / `False` plus a `WARNING` in the database check (the driver is replaced by a fake)
- metrics: names and route templates, business counters only after a successful commit, cache hit / miss / fallback, a sending failure never raises
- the notes counter: one gauge per count, a database failure only logged, the loop stops on a flag, and it is stopped before the pool is closed
- the connection pool: a connection goes back to the pool after a request (also after an error), the rollback comes before giving it back, no free connection gives `503` (busy or unreachable, told apart by the pool statistics)
- error tracking: nothing starts without a DSN, a `500` and the two `503` make exactly one event each (two different cards), `400`, `404` and `422` make none, the request id is a tag, and the note text, the body, the cookies and secret headers are never in an event
- the assistant: the service, the model client on a fake library object, the HTTP statuses `200`, `422`, `503`, `504`, no question text in the log; no network and no tokens
- the layers: `test_layers.py` reads the imports of every file and fails if a lower layer imports a higher one
- the cache: a second read comes from the cache, writes clean it only after the commit, a rollback leaves it untouched, a Redis failure or a damaged entry never breaks a request

The real database and Redis are checked by running the stack: CI starts it with Docker Compose and calls the API with `curl` from outside. Tests against a real Postgres and a real Redis are not written yet.

Every test with what it checks, and the gaps: [docs/tests.md](docs/tests.md).

## Deploy to AWS

The same `docker-compose.yml` runs on one EC2 server (Ubuntu 24.04, `t3.medium`) in AWS: a firewall that opens only the site (80) to everyone and SSH (22) to one address, a deploy branch that the server clones, a `.env` with random passwords made on the server, the assistant switched on by a key typed on the server, and a budget alert. HTTPS comes from Caddy (a certificate from Let's Encrypt, renewed by itself) on a free DuckDNS name, enabled with `docker-compose.prod.yml`. The step-by-step commands, the measured memory and disk, the cost and the limits (no backups, one server) are in [docs/deploy.md](docs/deploy.md).

## Production notes

Already in place:

- the image has a pinned base version, installs dependencies before copying the code (layer cache) and runs as a non-root user
- `.env` never enters the image (`.dockerignore` is an allowlist)
- health checks and a start order (`db` → `migrate` → `app` → `nginx`); a failed migration stops the start
- migrations are a separate one-shot step, not part of the app start
- networks are split by role: Nginx cannot reach the database, and only Nginx and Grafana (local address only) publish ports
- memory limits for every long-running service, based on a measurement
- metrics and a dashboard kept as files in the repository
- an error tracker (GlitchTip) with its own database and network, optional and never waited for; reports without the text of a note
- the production dependencies do not include the test tools

To be done next:

- build the image in CI, push it to a registry and only pull it on the server (now it is built where it runs)
- keep secrets in a secrets manager instead of a `.env` file on the server
- an own domain instead of the free DuckDNS name (the AWS deploy already has HTTPS through Caddy, see [docs/deploy.md](docs/deploy.md))
- bake `frontend/` into an Nginx image instead of a bind mount, so the server needs no source files
- several Uvicorn workers (or Gunicorn) for more than one CPU core
- a limit on the health query itself (`statement_timeout`); only the connection has a timeout, and it has not been tested against a silent host
- skip the access log line for the health route (now one line every 10 seconds)
- backups of the `pgdata` volume; migrations only go forward
- alerts on errors, latency and memory, and metrics of the containers (for example cAdvisor); an alert on a new card in the tracker
- sampling or a rate limit of the reports (a long outage sends one event per failed request), and a script that creates the tracker project and its DSN
- pgbouncer between the app and PostgreSQL when there are many app instances (the pool of one instance does not limit the others)
- a password for Redis if it is ever shared with other services (now it is reachable only inside the `backend` network)

## Known limitations

- Time stamps in logs use local time; switching logs and the database to UTC is planned.
- While Redis is down, every call to the cache writes its own `WARNING` (up to three per request) and each one still tries to reach Redis. A circuit breaker (stop calling the cache for a few seconds after a failure and log once) would remove the noise and the extra work.
- A request borrows a pool connection at the start and holds it until the end, also on a cache hit, so a hit saves the SQL query but not the connection. A lazy connection (borrow it only at the first SQL) would free the pool on cache hits.
- Ids that never exist are not cached, so repeated reads of them always reach the database.
- Redis evicts the least recently used keys when it is full. If the generation counter is evicted, the pages start again from generation `0`; stale pages are then bounded by the entry lifetime.
