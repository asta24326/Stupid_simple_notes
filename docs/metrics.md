# Metrics

The app sends technical and business metrics to StatsD; Graphite stores them and Grafana draws them.

```
app ──UDP 8125──▶ StatsD ──every 10 s──▶ carbon ──▶ whisper files
                                                        ▲
Grafana (127.0.0.1:3000) ──queries──▶ graphite-web ─────┘
```

StatsD, carbon and graphite-web run in one container (`graphite`).

## Concepts

| Type | Question it answers | StatsD line | Example here |
|---|---|---|---|
| counter | how many times did it happen? | `notes.created:1\|c` | requests, created notes, cache hits |
| timer | how long did it take? | `http.GET.api.notes.duration:12.5\|ms` | request duration |
| gauge | how much is it right now? | `notes.total:280\|g` | the number of notes |

**UDP, fire-and-forget.** The app sends a datagram and does not wait for an answer, so a slow or stopped metrics system cannot make a request wait. The price: a lost metric is lost silently.

**RED method.** For every service watch **R**ate (requests per minute), **E**rrors (per minute) and **D**uration (latency).

**Percentiles, not the average.** p95 = 20 ms means 95 of 100 requests were faster than 20 ms. An average hides a slow tail: a few very slow requests barely move it. Percentiles of different routes cannot be added or averaged.

**Push and pull.** Here the app **pushes** to StatsD. Prometheus, the common standard today, **pulls**: it reads a `/metrics` page of the app on a schedule, and a failed read is itself a visible signal. StatsD and Graphite are used here for the learning goal.

## Metric names

| Name | Type | Sent by |
|---|---|---|
| `http.{method}.{route}.status.{2xx\|3xx\|4xx\|5xx}` | counter | metrics middleware |
| `http.{method}.{route}.duration` | timer | metrics middleware |
| `notes.created`, `notes.updated`, `notes.deleted` | counter | `NotesService`, only after a successful commit |
| `cache.hit`, `cache.miss` | counter | `CachedNotesRepository` |
| `cache.fallback` | counter | `RedisCache`, on every failed Redis command |
| `agent.questions`, `agent.errors` | counter | `AgentService`: answered and failed questions of the assistant |
| `agent.search_errors` | counter | `AgentService`: the search for the context failed (the question was still answered) |
| `embeddings.notes`, `embeddings.errors` | counter | `NoteEmbeddingService`: notes that got an embedding, failed rounds of the background job |
| `agent.duration` | timer | `AgentService`, time of a whole question (all steps of the loop) |
| `agent.steps` | counter | `AgentService`: steps of the loop (model calls) |
| `agent.tool.<name>`, `agent.tool_errors` | counter | `AgentService`: tool calls by the name of the tool, and the calls that ended with an error |
| `agent.search_fallbacks` | counter | `AgentService`: `search_notes` fell back to the search by words |
| `agent.limit_reached` | counter | `AgentService`: an answer that was cut by the limit of steps or time (it is also counted as an answered question, so this counter is how the cut shows up) |
| `notes.total` | gauge | notes counter (see below), at startup and then every `NOTES_COUNT_INTERVAL_SECONDS` |

`{route}` is the **route template**, not the real path: `/api/notes/{note_id}` becomes `api.notes.note_id`. So the number of metrics does not grow with the number of notes. Every unknown path becomes `unknown`, and a method outside GET, POST, PUT, DELETE becomes `OTHER`, so a client cannot create new metrics.

In Graphite, counters are under `stats_counts.`, gauges under `stats.gauges.` and timers under `stats.timers.` (`median` is p50; `upper_95` and `upper_99` come from `percentThreshold` in `graphite/statsd-udp.js`).

## The client (`backend/app/observability/metrics/`)

`MetricsInterface` is the contract: `increment`, `timing`, `gauge`. `StatsdMetrics` implements it.

| Decision | Why |
|---|---|
| non-blocking UDP socket | `sendto` never waits |
| the host name is resolved at startup and then every 60 s in a background thread | DNS is blocking, so it must not run inside a request; a recreated Graphite container with a new IP is picked up |
| while no address is known, metrics are dropped | sending to a host name would run DNS inside the request |
| `OSError` is caught and logged at most once per 60 s | a network failure must neither break a request nor flood the log |

## Number of notes (gauge)

`backend/app/repositories/db/notes_total.py` counts the notes that are not deleted (`count_notes` in `repositories/db/notes_count.py`) and sends the number as the gauge `notes.total`. It runs in a background thread started by the `lifespan` of `main.py`: it counts at once at startup, then once per `NOTES_COUNT_INTERVAL_SECONDS` (3600 by default in the code, 10 in `docker-compose.yml` so the panel follows the demo).

| Decision | Why |
|---|---|
| a schedule, not a count after every request | `COUNT(*)` reads many rows; at hundreds of requests per second it would be a load of its own |
| one hour by default in the code | the total changes slowly, the counters `notes.created` and `notes.deleted` show the fast changes; the Compose file sets 10 seconds because the demo makes the total change in minutes and the table is small |
| a stop flag (`threading.Event`) instead of `sleep` | the thread must end before the pool is closed, and a sleeping thread cannot be woken |
| a database failure is logged and the loop goes on | the count must never break the app |
| StatsD repeats the last gauge value every 10 s | the graph stays continuous between two counts |

Between two counts the number can be as old as the interval (an hour in the code, 10 seconds in Compose); after a restart of Graphite alone the panel stays empty until the next count.

## Dashboard

`grafana/dashboards/notes.json` is loaded at startup through `grafana/provisioning/`, together with the data source (fixed `uid`, which the dashboard refers to).

| Panel | Shows |
|---|---|
| Requests per minute | all `/api/notes` requests |
| Errors per minute | 4xx (client mistakes) and 5xx (our failures) separately |
| List notes duration | p50, p95, p99 of `GET /api/notes` |
| Notes per minute | created, updated, deleted |
| Cache hit ratio | `hit / (hit + miss)` |
| Cache fallbacks per minute | failed Redis commands; normally zero |
| Assistant questions per minute | answered and failed questions to the model |
| Assistant answer time | p50 and p95 of a whole question (all steps of the loop) |
| Assistant problems per minute | the degradation that "answered" does not show: failed search of the documents, fallbacks to the search by words, tool errors, answers cut by a limit; all zeros means everything works |
| Assistant tool calls per minute | calls of every tool by name; a rise of `unknown` means the model asks for tools that do not exist |
| Steps per question | the average number of steps of the loop (1 means no tool was needed, a rise towards 4 means the model loops) |
| Embeddings per minute | the background job: notes embedded and failed rounds (the embedding endpoint is down) |
| Notes in total | the gauge `notes.total` |

Health checks are sent as metrics too, but the panels leave them out: Docker calls the route every 10 seconds.

StatsD sends a zero for a counter only after it has seen that counter since its own start, so a quiet counter would leave a gap. The panels of counters wrap the query in `transformNull(..., 0)`, which shows a zero line instead of an empty panel. A counter that has not happened yet does not exist in Graphite at all, so at the start the app sends a zero for every counter of the assistant and of the embeddings job (`register_metrics`), and the panels of failures show zeros, not "No data" (the same as for `cache.fallback`).

![Grafana dashboard Notes: the service](dashboards_examples/dashboard-service.png)

![Grafana dashboard Notes: the assistant](dashboards_examples/dashboard-assistant.png)

To change the dashboard: edit it in Grafana, export it (with "Export for sharing externally" off), replace `notes.json` and commit.

## Data and retention

`graphite/storage-schemas.conf` keeps 10 s points for 6 hours, 1 min points for 7 days and 10 min points for 90 days, in the volume `graphite_data`. Retention applies when a metric file is created; changing it later does not resize existing files.

## Limits

- Only network errors (`OSError`) are caught. A programming error inside the metrics code would reach the request.
- The latency panel covers only the list route.
- Only the app is instrumented: when the app itself is down, Nginx answers `502`, and the dashboard shows it only as missing traffic.
- There are no alerts and no metrics of the containers themselves (memory, CPU).
- UDP loss is invisible: a gap on a graph can mean no traffic or lost metrics.
- The first value of a brand-new metric can be lost: carbon creates at most 50 files per minute (`MAX_CREATES_PER_MINUTE`, a timer needs about twenty), which is the likely reason a first delete was not counted. Later values are recorded.
