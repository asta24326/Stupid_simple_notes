# Error tracking

Unexpected errors are sent to an error tracker (Sentry protocol): one card per problem, with a traceback, a counter and the request id. The tracker is optional: without a DSN the SDK does nothing, and a stopped tracker changes neither the answers nor the latency of the API.

```
app (FastAPI + sentry-sdk) ──HTTP, in a background thread──▶ glitchtip :8000 ──▶ glitchtip-db (its own PostgreSQL)
                                                                   ▲
Browser ──▶ http://localhost:8001 ─────────────────────────────────┘
```

![Issues in GlitchTip after `make chaos-db`](error-tracker-issues.png)

![An error card: tags, exception and the cause](error-card.png)

## Logs, metrics, errors

| Signal | Question it answers | Where | Open it first when |
|---|---|---|---|
| metrics | how many, how often, how slow? Was there a spike? | Grafana, `http://127.0.0.1:3000` | someone says "it is slow" or "it is down" |
| errors | which bug or failure, where in the code, since which version? | GlitchTip, `http://localhost:8001` | the 5xx panel in Grafana grew |
| logs | what happened around one request? | `docker compose logs app` | you have a card and want its surroundings |

The link between them is the request id: it is in every log line and a tag on every card (`docker compose logs app | grep demo-5`).

## Words used here

| Term | Meaning |
|---|---|
| SDK (Software Development Kit) | here: the library `sentry-sdk` inside the app. It catches an error, packs it and sends it. It stores and shows nothing |
| tracker | a separate server that receives, stores, groups and shows the events: Sentry or GlitchTip. They speak the same protocol, so the same SDK works with both |
| DSN (Data Source Name) | one string with the address of the tracker, a project id and a public key: `http://key@glitchtip:8000/1`. The key only allows sending events, not reading them. An empty DSN turns the SDK off |
| event | one report about one error |
| issue (a card) | all equal events grouped in one entry with a counter |
| fingerprint | what makes events "equal": by default the type of the exception and the place in the code. Two exception types make two cards |
| environment | where the code runs: `local`, `staging`, `production` |
| release | which version of the code. The Makefile sets it to the short git hash |
| breadcrumbs | the last log lines and events before the error, kept in the card |

## What is reported

Only what the **service** did wrong, never what the client did wrong.

| Situation | Answer | Card | Level |
|---|---|---|---|
| unexpected exception | 500 | the type of the exception (for example `OperationalError`) | error |
| the pool is full: all connections are in use | 503 | `DatabaseBusyError` | warning |
| the pool cannot open connections: the database does not answer | 503 | `DatabaseUnreachableError` | error |
| 400, 404, 422 | 4xx | none | none |

4xx are the client's mistakes: the service worked correctly, and thousands of cards "note not found" would hide the real ones. They are visible as numbers in Grafana and as `WARNING` lines in the log.

**Busy or unreachable.** Both end as a `PoolTimeout` after the same wait, so the exception alone does not tell them apart. The pool statistics do. Measured on a real pool:

| | busy | unreachable |
|---|---|---|
| `pool_size` | equals the maximum (all connections are open and in use) | below the maximum (the pool tries to open connections and fails) |
| `connections_errors` | 0 | grows |

The rule in `provide_notes_service`: `pool_size >= pool.max_size` is `DatabaseBusyError`, otherwise `DatabaseUnreachableError`. After `make chaos-db` the first requests get a `500` (the open connections of the pool are dead: `OperationalError: the connection is lost`), the following ones a `503` after the 2 s timeout (`DatabaseUnreachableError`): two cards, two stages of one outage.

**Explicit reports.** The SDK would also turn every `logger.error` into an event. That is switched off (`LoggingIntegration(event_level=None)`): a card appears only where the code calls `sentry_sdk.capture_exception`, in the three handlers of `handlers/errors.py`. Changing the level of a log line can no longer create or remove a card by accident, and an error is never reported twice.

## What the SDK sends and when

1. An error ends in one of the three handlers, which call `capture_exception`.
2. The SDK adds the context: the tag `request_id` (set by the request id middleware at the start of the request, so every event of that request has it), `environment`, `release`.
3. `before_send` removes what must not leave the app.
4. The event goes to a queue in memory; a background thread posts it to the tracker.

The request never waits for the tracker. If the tracker is down the event is dropped after a failed attempt, with no retries in the request path. At shutdown the SDK waits up to two seconds for pending events. Checked: with the tracker stopped the answers and their timing were the same.

## Privacy

A card must never hold the text of a note. Four layers:

| Layer | Setting | What it blocks |
|---|---|---|
| `data_collection` | `user_info` off, `cookies` off, headers as a white list, `http_bodies` empty, query parameters as a white list (`limit`, `offset`), `database_query_data` off, `stack_frame_variables` off | everything the SDK collects by itself: IP and user data, cookies, secret headers, the request body (the note text), the values of local variables and of SQL queries. Every category is named, because an omitted one falls back to a default that collects. It replaces the older `send_default_pii`, which is deprecated |
| `include_local_variables=False`, `max_request_body_size="never"` | the older options for the same two things | a second line of defence |
| filter `remove_private_data` (`before_send`) | removes `data` and `cookies`, keeps only the headers `user-agent`, `content-type`, `content-length`, `x-request-id` | a safety net if one of the settings above changes; a white list, so a new secret header is dropped by default |

**Breadcrumbs are as clean as the logs.** They hold our log lines, so the rule "the text of a note never reaches a log" now also protects the reports (the 422 handler logs only `loc` and `type`, never `input`).

Checked with a real failing request: the event holds the method, the url, the four safe headers and `limit=5&token=[Filtered]` for the query `?limit=5&token=abc` (a parameter that is not on the white list is filtered), no user, no body, no cookies, no variables of the stack frames. Checked three ways: a unit test of the filter, a component test with a failing request that carries a text and a token (neither is in the event), and a dump of the whole tracker database after a real outage: the text of the note was found 0 times.

## The tracker

GlitchTip is a light open source tracker with the Sentry protocol. Self-hosted Sentry needs dozens of containers and gigabytes of memory; Sentry cloud would send data to an external service and needs an account. GlitchTip fits the stack and a demo that starts without any account.

| Service | Image | Job |
|---|---|---|
| `glitchtip` | `glitchtip/glitchtip:6` | one container (`SERVER_ROLE: all_in_one`: web, background worker, migrations at start); UI on `127.0.0.1:8001` |
| `glitchtip-db` | `postgres:16` | its own database, volume `glitchtip_db_data`, started with `max_locks_per_transaction=512` (GlitchTip uses partitioned tables and fails with "out of shared memory" otherwise) |

Both have the profile `errors` (`make errors`), so a plain `make build` does not start them. Memory limits: 512 MB and 256 MB; measured about 200-360 MiB and 70-140 MiB. Valkey (a Redis fork) is switched off with `VALKEY_URL: ""`: PostgreSQL then does the queue, cache and sessions, one container less.

**Networks.** `tracking` (`internal`: `app`, `glitchtip`, `glitchtip-db`) and `tracker_ui` (normal: `glitchtip`, so its port can be published). The tracker cannot reach the notes database or Redis, and `app` does not depend on it (no `depends_on`).

**Addresses.** The browser uses `http://localhost:8001` (the published port). The app, inside the Docker network, uses `glitchtip:8000` (the service name and the port inside the container). So the DSN in `.env` is `http://<key>@glitchtip:8000/1`, not the one with `localhost:8001` that the tracker shows. With `make run` (the app on the host) it is the other way round: `localhost:8001`.

## First start

```bash
cp .env.example .env        # GLITCHTIP_DB_PASSWORD and GLITCHTIP_SECRET_KEY are in it; set your own
make errors                 # the whole stack plus the tracker
```

1. Open http://localhost:8001, register (the e-mail is not used, mails go to the container log).
2. Create an organization and a project (platform FastAPI).
3. Copy the DSN of the project into `.env`, replacing `localhost:8001` with `glitchtip:8000`: `SENTRY_DSN=http://<key>@glitchtip:8000/1`.
4. `make build` recreates `app` with the DSN.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `SENTRY_DSN` | empty (SDK off) | where to send the events |
| `SENTRY_ENVIRONMENT` | `local` | the label `environment` of every event; without it the SDK would say `production` |
| `SENTRY_RELEASE` | git hash from `make` | the label `release`; empty when the app is started without `make` |
| `GLITCHTIP_DB_PASSWORD` | none, required by Compose | password of the tracker database |
| `GLITCHTIP_SECRET_KEY` | none, required by Compose | secret key of GlitchTip (`openssl rand -hex 32`) |

The two `GLITCHTIP_*` variables are required even when the profile is not used: Compose checks `${VAR:?...}` for every service, also for one that is not started. `.env.example` has working values.

## Tests

`unit/test_sentry_setup.py` (8) and `component/test_error_reporting.py` (9): no network, a transport that collects the events in a list. See [tests.md](tests.md).

## Limits

- The project and the DSN are created by hand in the UI (4 steps above). A script that creates them through the API would make `make errors` one command.
- Many requests in a shared outage mean many events; the tracker groups them, but there is no sampling (`sample_rate`) and no rate limit in the SDK.
- No alert rules: nobody is told about a new card (only by opening the tracker).
- `server_name` is the container id.
- The tracker is not backed up, and the retention of events is left at the GlitchTip default.
- Out of scope: performance traces, log collection.
