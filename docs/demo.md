# Demo script

A story of about seven minutes that shows what the stack does when things break. Every command is a `make` target; the answers below were recorded on a real run.

Prepare: `make demo` (stack plus imitated users), open Grafana at http://127.0.0.1:3000 → dashboard **Notes**, time range **Last 15 minutes**, refresh every 10 s.

## The story

| # | Step                         | Command                 | API answers                                               | Dashboard                                                                     | What to say                                                                                                                                                                                                                                           |
| - | ---------------------------- | ----------------------- | --------------------------------------------------------- | ----------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1 | Normal life                  | (nothing)               | 200, 201                                                  | requests, notes created / updated / deleted, p50 / p95 / p99, cache hit ratio | RED: rate, errors, duration. The dashboard comes from a file in git                                                                                                                                                                                   |
| 2 | Heavy load                   | `make load`           | 200                                                       | requests per minute jumps, p99 grows                                          | the tail of the latency shows first; the average would hide it                                                                                                                                                                                        |
| 3 | Redis stops                  | `make chaos-redis`    | still 200 and 201, a few ms slower                        | **Cache fallbacks** peak, hit ratio falls                               | the cache is optional: the app answers from the database and logs a warning                                                                                                                                                                           |
| 4 | Graphite stops               | `make chaos-graphite` | still 200                                                 | panels stop moving                                                            | metrics are fire-and-forget UDP: a dead metrics system cannot break a request                                                                                                                                                                         |
| 5 | PostgreSQL stops             | `make chaos-db`       | notes routes **500**, then **503**; `/api/health` **503** | **Errors per minute**: 5xx rises                                        | the app is alive but cannot work; the health check says so. The first requests fail with a `500` (the open connections of the pool are dead), the next ones with a `503` after the 2 s timeout (the pool cannot open new ones). With the tracker (see below) these are two cards                                                                                                                               |
| 6 | The app is starved of memory | `make chaos-app`      | **502** from Nginx                                  | traffic drops to zero                                                         | the kernel kills the process, Docker restarts it in a loop (`docker inspect notes_taker-app-1 --format 'restarts={{.RestartCount}} oom={{.State.OOMKilled}}'`). A dead app cannot report its own death: the signal is the **missing** traffic |
| 7 | Everything back              | `make restore`        | 200                                                       | traffic returns                                                               | the limits and the restart policy are in the compose file                                                                                                                                                                                             |

Between steps run `make restore`, so each failure is shown on its own.

## Statuses seen in the experiment

| Situation              | Notes routes  | `/api/health`                   | Who answers |
| ---------------------- | ------------- | --------------------------------- | ----------- |
| normal                 | 200, 201, 404 | 200                               | app         |
| Redis stopped          | 200, 201, 404 | 200                               | app         |
| Graphite stopped       | 200, 201, 404 | 200                               | app         |
| PostgreSQL stopped     | **500** at first, then **503** (after the 2 s pool timeout) | **503** (after about 0.4 s) | app         |
| app down or restarting | **502** | **502**                     | Nginx       |

The 5xx panel counts only what the app itself sends (500 and 503). The 502 of a dead app comes from Nginx, which has no metrics here.

## The error tracker (optional)

The same outage seen as errors, not as numbers. Details and the first start: [error-tracking.md](error-tracking.md).

Prepare: `make errors`, open http://localhost:8001, create a project and put its DSN into `.env` (with the host `glitchtip:8000`), then `make build`.

| Step | Command | What the tracker shows | What to say |
|---|---|---|---|
| 1. stop the database | `make chaos-db` | nothing yet | the dashboard said that 5xx grew; the tracker will say why |
| 2. a few requests | `curl -s -X POST http://localhost/api/notes -H 'Content-Type: application/json' -H 'X-Request-Id: demo-5' -d '{"text":"secret note text"}'` (5 times; use `POST`, a `GET` may come from the cache) | **two cards**: `OperationalError: the connection is lost` (2 events, the `500` answers) and `DatabaseUnreachableError: Cannot open database connections` (3 events, the `503` answers) | two stages of one outage: the open connections died, then the pool could not open new ones |
| 3. open a card | click it | tag `request_id = demo-5`, the traceback, the cause `PoolTimeout`, the breadcrumbs with the log line | the request id links the card with the log: `docker compose logs app \| grep demo-5` |
| 4. look for the text | search the page for `secret` | nothing | the text of a note never reaches the tracker (checked also by a dump of the tracker database) |
| 5. back to normal | `make restore` | the counters stop growing | |

A `404` or a `422` makes no card: they are the client's mistakes (they show on the dashboard and in the log). With the tracker stopped (`docker compose stop glitchtip`) the answers and their timing do not change: events are dropped, never waited for.

![Issues in GlitchTip after `make chaos-db`](error-tracker-issues.png)

## Two traps

- `docker compose stop app` and `docker compose kill app` are **manual stops**: Docker will not restart the container, whatever `restart: unless-stopped` says. A crash that triggers the restart policy has to come from the process itself, which is why `chaos-app` uses an out-of-memory kill.
- `docker update` is not part of the compose file, so a plain `docker compose up -d app` leaves the small limit in place. `make restore` uses `--force-recreate` for this reason.

## The notes of the bots

70% of what the bots do is reading (the list, a note, and sometimes a note that does not exist, for the `404` on the error panel) and 30% is writing (create, change, delete, in equal parts), like in a real notes app. The bots create notes that look like real ones (a title and a paragraph or a list, see `scripts/demo_notes.py`; the data that stays, for a new machine, is put in by the seeder, see [deploy.md](deploy.md)) and sometimes add a line about the progress. `python3 scripts/simulate_users.py --minutes 2 --failures 4 --fail-url http://app:8000` also makes the app fail on purpose 4 times (needs `DEMO_ENDPOINTS_ENABLED=true`): this is what the button **Start demo** runs, on a laptop as well as on the server (see [deploy.md](deploy.md)). `python3 scripts/simulate_users.py --seed 12` creates 12 notes and keeps them: the data of a fresh server (the note about a trip in 2025 is always there). Without `--seed` the users delete their notes when they stop.

## Useful commands during the demo

```bash
docker compose ps -a                              # status of every service
docker compose logs -f app                        # log of the app
docker stats --no-stream                          # memory and CPU
docker compose logs app | grep -E "WARNING|ERROR" # only problems
docker compose --profile demo stop simulator      # stop the imitated users (make demo-stop)
```

## Ideas for later

- Nginx metrics (status codes from its access log) to see 502 on the dashboard
- an alert on "no requests for N minutes"
- a driver, human or program, that picks a scenario, runs it and checks the expected result; the `make` targets above are its natural interface
