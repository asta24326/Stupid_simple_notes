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
| gauge | how much is it right now? | `pool.busy:3\|g` | supported by the client, not used yet |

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

`{route}` is the **route template**, not the real path: `/api/notes/{note_id}` becomes `api.notes.note_id`. So the number of metrics does not grow with the number of notes. Every unknown path becomes `unknown`, and a method outside GET, POST, PUT, DELETE becomes `OTHER`, so a client cannot create new metrics.

In Graphite, counters are under `stats_counts.` and timers under `stats.timers.` (`median` is p50; `upper_95` and `upper_99` come from `percentThreshold` in `graphite/statsd-udp.js`).

## The client (`backend/app/metrics/`)

`MetricsInterface` is the contract: `increment`, `timing`, `gauge`. `StatsdMetrics` implements it.

| Decision | Why |
|---|---|
| non-blocking UDP socket | `sendto` never waits |
| the host name is resolved at startup and then every 60 s in a background thread | DNS is blocking, so it must not run inside a request; a recreated Graphite container with a new IP is picked up |
| while no address is known, metrics are dropped | sending to a host name would run DNS inside the request |
| `OSError` is caught and logged at most once per 60 s | a network failure must neither break a request nor flood the log |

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

Health checks are sent as metrics too, but the panels leave them out: Docker calls the route every 10 seconds.

To change the dashboard: edit it in Grafana, export it (with "Export for sharing externally" off), replace `notes.json` and commit.

## Data and retention

`graphite/storage-schemas.conf` keeps 10 s points for 6 hours, 1 min points for 7 days and 10 min points for 90 days, in the volume `graphite_data`. Retention applies when a metric file is created; changing it later does not resize existing files.

## Limits

- Only network errors (`OSError`) are caught. A programming error inside the metrics code would reach the request.
- The latency panel covers only the list route.
- There are no alerts and no metrics of the containers themselves (memory, CPU).
- UDP loss is invisible: a gap on a graph can mean no traffic or lost metrics.
- The first value of a brand-new metric can be lost: carbon creates at most 50 files per minute (`MAX_CREATES_PER_MINUTE`, a timer needs about twenty), which is the likely reason a first delete was not counted. Later values are recorded.
