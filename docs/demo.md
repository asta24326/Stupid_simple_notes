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
| 5 | PostgreSQL stops             | `make chaos-db`       | notes routes **500**, `/api/health` **503** | **Errors per minute**: 5xx rises                                        | the app is alive but cannot work; the health check says so, and the failure is logged once per request with a traceback                                                                                                                               |
| 6 | The app is starved of memory | `make chaos-app`      | **502** from Nginx                                  | traffic drops to zero                                                         | the kernel kills the process, Docker restarts it in a loop (`docker inspect notes_taker-app-1 --format 'restarts={{.RestartCount}} oom={{.State.OOMKilled}}'`). A dead app cannot report its own death: the signal is the **missing** traffic |
| 7 | Everything back              | `make restore`        | 200                                                       | traffic returns                                                               | the limits and the restart policy are in the compose file                                                                                                                                                                                             |

Between steps run `make restore`, so each failure is shown on its own.

## Statuses seen in the experiment

| Situation              | Notes routes  | `/api/health`                   | Who answers |
| ---------------------- | ------------- | --------------------------------- | ----------- |
| normal                 | 200, 201, 404 | 200                               | app         |
| Redis stopped          | 200, 201, 404 | 200                               | app         |
| Graphite stopped       | 200, 201, 404 | 200                               | app         |
| PostgreSQL stopped     | **500** | **503** (after about 0.4 s) | app         |
| app down or restarting | **502** | **502**                     | Nginx       |

The 5xx panel counts only what the app itself sends (500 and 503). The 502 of a dead app comes from Nginx, which has no metrics here.

## Two traps

- `docker compose stop app` and `docker compose kill app` are **manual stops**: Docker will not restart the container, whatever `restart: unless-stopped` says. A crash that triggers the restart policy has to come from the process itself, which is why `chaos-app` uses an out-of-memory kill.
- `docker update` is not part of the compose file, so a plain `docker compose up -d app` leaves the small limit in place. `make restore` uses `--force-recreate` for this reason.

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
