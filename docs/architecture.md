# Architecture

```text
Browser (React, TypeScript, Tailwind)
   |  /api/* through a same-origin proxy
   v
FastAPI service <----> PostgreSQL <----> Worker
                                        |
                                        v
                              HTTP(S) checks to permitted targets
```

The API and the worker share one Python codebase and run as separate
processes. They communicate only through PostgreSQL, so either can restart
without losing the other's work.

## Setups

| File | Purpose |
|---|---|
| `docker-compose.yml` | Development: live reload, test tools, API on its own port |
| `docker-compose.demo.yml` | Production images with demo monitors |
| `docker-compose.e2e.yml` | The demo setup plus browser tests, with its own database |

In the production images, Caddy serves the built UI and forwards `/api` to the
API. It is the only container with a published port.

## How a check runs

1. About once a second, the worker records a heartbeat and claims due monitors.
   Claiming also schedules each monitor's next check, in the same transaction.
2. It sends the requests at the same time, outside any transaction.
3. In one transaction it stores the result, updates the monitor's last check
   time and, if the thresholds are reached, opens or resolves an incident and
   records an alert.

A claimed monitor is not due again until its interval has passed, and the
longest timeout is shorter than the shortest interval. Checks of one monitor
therefore do not overlap. If the worker or database fails during a check, that
check leaves a gap in the history.

The [threat model](threat-model.md) covers which addresses can be checked.

## Other worker tasks

Next to the checks, the worker sends due webhooks and deletes old check results.
Both run separately, so a slow receiver or a long cleanup does not delay checks.

## How history is summarized

`/api/v1/monitors/{id}/history` groups checks into equal periods for the last
hour, 24 hours or 7 days. Each period covers at least two check intervals, so
normal scheduling delays do not look like gaps in monitoring. Periods without
checks are returned as empty rather than skipped. Everything is calculated from
the stored checks on each request, so there are no separate totals to keep in
sync.

## Health endpoints

| Endpoint | Answers | Does not answer |
|---|---|---|
| `/api/v1/health/live` | Is the API process running? | Database state |
| `/api/v1/health/ready` | Can the API query PostgreSQL? | Worker state |
| `/api/v1/overview` (login required) | Has the worker reported in the last 15 seconds? | State of the monitored services |

They are separate so that a database outage does not look like a crashed API,
which would cause a process supervisor to restart it for no benefit.

## Database changes

Alembic migrations in `backend/alembic/versions` define the schema. The API
container applies them each time it starts. A test fails if a model changes
without a matching migration.

## Decision records

- [ADR 0001: architecture](adr/0001-architecture.md)
- [ADR 0002: login and deletion](adr/0002-login-and-deletion.md)
- [ADR 0003: incidents and alerts](adr/0003-incidents-and-alerts.md)
- [ADR 0004: webhooks, cleanup and the status page](adr/0004-webhooks-cleanup-status-page.md)
