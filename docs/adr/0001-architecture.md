# ADR 0001: Modular monolith with a separate worker

**Status:** accepted, December 2026. The API, the UI
and the `monitors` table exist so far. The worker and the other tables below are
design decisions for later phases.

## Context

Checks must run on a schedule whether or not anyone is using the API, survive
restarts, and never create duplicate incidents. One person maintains the project.

## Decisions

**One codebase, two processes.** The API and worker share models and rules but
run separately. FastAPI background tasks are tied to a request and live in the
API process, so they cannot provide durable scheduling. Microservices would add
network contracts without solving a problem this project has.

**PostgreSQL coordinates the work, with no message broker.** The worker claims
due monitors using `SELECT ... FOR UPDATE SKIP LOCKED`. In the same short
transaction it sets `next_check_at` to now plus the interval, then commits and
sends the request outside the transaction. Consequences:

- Two workers cannot claim the same due check.
- Timeouts must be shorter than intervals, so checks of one monitor do not overlap.
- After downtime each monitor is checked once, with no burst of catch-up checks.
- A crash during a check loses that check. It appears as a gap, never as a success.

**Synchronous SQLAlchemy.** FastAPI runs synchronous endpoints in a thread pool,
which is enough at this scale and simpler to test and debug than async sessions.

**API conventions.** Everything is under `/api/v1`. Errors share one shape:

```json
{"error": {"code": "database_unavailable", "message": "The database is not reachable."}}
```

Clients branch on `code`; `message` is for people. Lists use `limit` and
`offset` and return `{"items": [...], "total": 0}`.

**Schema.** The full set of tables will be `monitors`, `check_results`, `incidents`,
`notification_events` and `worker_heartbeats`, all with timezone-aware UTC
timestamps. A partial unique index will allow at most one open incident per
monitor, so the database enforces that rule even if application code has a bug.

## Trade-offs

- Polling adds up to one poll interval of delay to each check.
- `offset` pagination slows down on deep pages. Check history may need keyset
  pagination if it grows large.
